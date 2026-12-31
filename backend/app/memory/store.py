"""Long-term memory: short facts the mentor chose to keep, recalled by meaning."""

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Memory
from app.rag.engine import embed

MAX_MEMORIES = 100
DUPLICATE = 0.92


def _all(db: Session, user_id: str) -> list[Memory]:
    return list(
        db.scalars(
            select(Memory).where(Memory.user_id == user_id).order_by(Memory.created_at.desc())
        )
    )


def remember(db: Session, user_id: str, fact: str) -> str:
    fact = fact.strip()[:300]
    if not fact:
        return "Nothing to save."
    existing = _all(db, user_id)
    if existing:
        vectors = np.array(embed([fact, *(m.content for m in existing)]))
        if (vectors[1:] @ vectors[0]).max() >= DUPLICATE:
            return "Already remembered."
    for old in existing[MAX_MEMORIES - 1 :]:
        db.delete(old)
    db.add(Memory(user_id=user_id, content=fact))
    db.commit()
    return "Saved."


def recall(db: Session, user_id: str, query: str, k: int = 6) -> list[str]:
    memories = _all(db, user_id)
    if len(memories) <= k:
        return [m.content for m in memories]
    vectors = np.array(embed([query, *(m.content for m in memories)]))
    best = np.argsort(-(vectors[1:] @ vectors[0]))[:k]
    return [memories[i].content for i in best]
