import os
import tempfile

# Must be set before the app reads its settings.
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = ""
os.environ["SUPABASE_URL"] = "https://project.supabase.co"
os.environ["SUPABASE_JWT_SECRET"] = "s" * 40
os.environ["LLM_PROVIDERS"] = "ollama"
os.environ["OLLAMA_MODEL"] = "test-model"
os.environ["GUEST_DAILY_CALLS"] = "60"
os.environ["DEMO_SESSIONS_PER_IP_HOUR"] = "1000"

import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.rag import engine
from app.services import llm as llm_module
from app.services.llm import LLMResult


@pytest.fixture(autouse=True)
def fast_models(monkeypatch):
    """Bag-of-words vectors and overlap reranking: deterministic, no model download."""

    def embed(texts):
        vectors = []
        for text in texts:
            vector = [0.0] * 256
            for token in engine.tokenize(text):
                vector[int(hashlib.md5(token.encode()).hexdigest(), 16) % 256] += 1
            norm = sum(v * v for v in vector) ** 0.5 or 1
            vectors.append([v / norm for v in vector])
        return vectors

    class Reranker:
        def predict(self, pairs):
            return [len(set(engine.tokenize(q)) & set(engine.tokenize(t))) for q, t in pairs]

    monkeypatch.setattr(engine, "embed", embed)
    monkeypatch.setattr("app.memory.store.embed", embed)
    monkeypatch.setattr(engine, "_reranker", Reranker)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def guest(client):
    token = client.post("/api/auth/demo").json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def script(monkeypatch):
    """Queue model replies: a dict becomes JSON, a list becomes tool calls."""
    replies, prompts = [], []

    def stream(self, messages, *, task, **kwargs):
        prompts.append((task, messages, kwargs))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, list):
            calls = [
                {
                    "id": f"c{i}",
                    "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)},
                }
                for i, (name, args) in enumerate(reply)
            ]
            yield LLMResult("", calls)
            return
        text = json.dumps(reply) if isinstance(reply, dict) else reply
        yield text
        yield LLMResult(text)

    monkeypatch.setattr(llm_module.LLM, "stream", stream)
    replies_and_prompts = type("Script", (), {"replies": replies, "prompts": prompts})
    return replies_and_prompts
