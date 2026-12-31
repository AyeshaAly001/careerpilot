"""Guest sessions, preloaded with a fictional CV so visitors can try everything at once."""

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.tables import CV, Chunk, User, new_id
from app.rag import engine
from app.services.cvs import add_cv


def purge_expired(db: Session) -> None:
    cutoff = datetime.now(UTC) - timedelta(hours=get_settings().guest_ttl_hours)
    expired = list(db.scalars(select(User).where(User.is_guest, User.created_at < cutoff)))
    for user in expired:
        delete_user(db, user)


def delete_user(db: Session, user: User) -> None:
    engine.delete_index(list(db.scalars(select(CV.id).where(CV.user_id == user.id))))
    db.delete(user)  # everything else cascades
    db.commit()


def create_guest(db: Session) -> User:
    purge_expired(db)
    user = User(id=f"guest-{new_id()}", is_guest=True)
    db.add(user)
    db.flush()
    cvs = get_settings().datasets_dir / "cvs"
    text = (cvs / "ml_engineer.txt").read_text()
    profile = json.loads((cvs / "ml_engineer.profile.json").read_text())
    cv = add_cv(db, user.id, "Sample CV (fictional).pdf", [text], status="ready", profile=profile)
    engine.index_chunks(list(db.scalars(select(Chunk).where(Chunk.cv_id == cv.id))))
    return user
