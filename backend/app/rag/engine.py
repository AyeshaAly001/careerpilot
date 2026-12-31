"""Hybrid retrieval: dense vectors + BM25, fused by rank, then reranked by a cross-encoder."""

import re
import threading
from functools import lru_cache

from rank_bm25 import BM25Plus
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.tables import Chunk

# Loading torch models from two request threads at once is wasteful and not always safe.
_load_lock = threading.Lock()
STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "been",
    "by",
    "did",
    "do",
    "does",
    "for",
    "from",
    "had",
    "has",
    "have",
    "how",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "their",
    "there",
    "they",
    "this",
    "to",
    "was",
    "were",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "with",
    "you",
    "your",
}


@lru_cache
def _embedder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(get_settings().embedding_model)


@lru_cache
def _reranker():
    from sentence_transformers import CrossEncoder

    return CrossEncoder(get_settings().reranker_model)


@lru_cache
def _collection():
    import chromadb
    from chromadb.config import Settings

    client = chromadb.PersistentClient(
        str(get_settings().data_dir / "chroma"), Settings(anonymized_telemetry=False)
    )
    return client.get_or_create_collection(
        "cv_chunks", embedding_function=None, metadata={"hnsw:space": "cosine"}
    )


def _load(factory):
    with _load_lock:
        return factory()


def warm_up() -> None:
    embed(["warm up"])
    if get_settings().rerank_enabled:
        _load(_reranker).predict([("warm", "up")])


def embed(texts: list[str]) -> list[list[float]]:
    return _load(_embedder).encode(texts, normalize_embeddings=True).tolist()


def index_chunks(chunks: list[Chunk]) -> None:
    if chunks:
        _load(_collection).upsert(
            ids=[c.id for c in chunks],
            embeddings=embed([f"{c.section}: {c.text}" for c in chunks]),
            metadatas=[{"cv_id": c.cv_id} for c in chunks],
        )


def delete_index(cv_ids: list[str]) -> None:
    if cv_ids:
        _load(_collection).delete(where={"cv_id": {"$in": cv_ids}})


def tokenize(text: str) -> list[str]:
    # Keeps terms such as c++, c#, node.js and ci/cd searchable.
    words = re.findall(r"[a-z0-9][a-z0-9+#./-]*", text.lower())
    return [w.rstrip("./-") for w in words if w not in STOPWORDS]


def dense_rank(cv_id: str, chunks: list[Chunk], query: str, k: int) -> list[str]:
    collection = _load(_collection)
    stored = collection.get(where={"cv_id": cv_id}, include=[])["ids"]
    if len(stored) < len(chunks):  # e.g. a redeploy onto an empty disk
        index_chunks(chunks)
    hits = collection.query(
        query_embeddings=embed([query]), n_results=min(k, len(chunks)), where={"cv_id": cv_id}
    )
    return hits["ids"][0]


def keyword_rank(chunks: list[Chunk], query: str, k: int) -> list[str]:
    terms = set(tokenize(query))
    corpus = [tokenize(f"{c.section} {c.text}") for c in chunks]
    if not terms or not any(corpus):
        return []
    scores = BM25Plus([doc or [""] for doc in corpus]).get_scores(list(terms))
    ranked = sorted(range(len(chunks)), key=lambda i: -scores[i])
    # BM25Plus scores every document above zero, so require a real term overlap.
    return [chunks[i].id for i in ranked if terms & set(corpus[i])][:k]


def fuse(rankings: list[list[str]], k: int = 60) -> list[str]:
    """Reciprocal rank fusion: needs no score calibration between retrievers."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking):
            scores[item] = scores.get(item, 0) + 1 / (k + rank + 1)
    return sorted(scores, key=lambda item: -scores[item])


def retrieve(
    db: Session, cv_id: str, query: str, k: int = 5, mode: str = "rerank", pool: int = 12
) -> list[Chunk]:
    """mode: dense | keyword | hybrid | rerank. The eval harness compares all four."""
    chunks = list(db.scalars(select(Chunk).where(Chunk.cv_id == cv_id).order_by(Chunk.ordinal)))
    if not chunks:
        return []
    by_id = {c.id: c for c in chunks}
    if mode == "keyword":
        ids = keyword_rank(chunks, query, k)
    elif mode == "dense":
        ids = dense_rank(cv_id, chunks, query, k)
    else:
        ids = fuse([dense_rank(cv_id, chunks, query, pool), keyword_rank(chunks, query, pool)])
        if mode == "rerank" and get_settings().rerank_enabled:
            pairs = [(query, f"{by_id[i].section}: {by_id[i].text}") for i in ids if i in by_id]
            kept = [i for i in ids if i in by_id]
            scores = _load(_reranker).predict(pairs)
            ids = [i for _, i in sorted(zip(scores, kept), key=lambda pair: -pair[0])]
    return [by_id[i] for i in ids if i in by_id][:k]
