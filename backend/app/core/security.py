"""Identity: Supabase access tokens for accounts, short-lived signed tokens for guests."""

import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.models.tables import LLMCall, User

GUEST_ISSUER = "careerpilot-demo"
bearer = HTTPBearer(auto_error=False)


@lru_cache
def guest_secret() -> str:
    settings = get_settings()
    if settings.demo_secret:
        return settings.demo_secret
    path = settings.data_dir / "demo_secret"
    if not path.exists():
        path.touch(mode=0o600)
        path.write_text(secrets.token_urlsafe(48))
    return path.read_text()


def issue_guest_token(user_id: str) -> str:
    expires = datetime.now(UTC) + timedelta(hours=get_settings().guest_ttl_hours)
    claims = {"sub": user_id, "iss": GUEST_ISSUER, "exp": expires}
    return jwt.encode(claims, guest_secret(), algorithm="HS256")


@lru_cache
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(
        f"{get_settings().supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
    )


def _decode_supabase(token: str) -> dict:
    settings = get_settings()
    options = {"require": ["exp", "sub"]}
    if jwt.get_unverified_header(token).get("alg") == "HS256":
        if not settings.supabase_jwt_secret:
            raise jwt.InvalidTokenError("HS256 tokens are not accepted")
        key, algorithms = settings.supabase_jwt_secret, ["HS256"]
    else:
        key, algorithms = _jwks().get_signing_key_from_jwt(token).key, ["ES256", "RS256"]
    return jwt.decode(
        token,
        key,
        algorithms=algorithms,
        audience="authenticated",
        issuer=f"{settings.supabase_url.rstrip('/')}/auth/v1",
        options=options,
    )


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(401, "Your session has expired. Please sign in again.")
    if credentials is None:
        raise unauthorized
    token = credentials.credentials
    try:
        issuer = jwt.decode(token, options={"verify_signature": False}).get("iss")
        if issuer == GUEST_ISSUER:
            claims = jwt.decode(token, guest_secret(), algorithms=["HS256"], issuer=GUEST_ISSUER)
            user = db.get(User, claims["sub"])
        elif get_settings().supabase_url:
            claims = _decode_supabase(token)
            user = db.get(User, claims["sub"])
            if user is None:
                user = db.merge(User(id=claims["sub"], email=claims.get("email")))
                db.commit()
        else:
            raise unauthorized
    except jwt.PyJWTError as exc:
        raise unauthorized from exc
    if user is None:  # the guest was cleaned up
        raise unauthorized
    return user


def ai_user(user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
    """Guards endpoints that spend provider quota."""
    settings = get_settings()
    limit = settings.guest_daily_calls if user.is_guest else settings.user_daily_calls
    since = datetime.now(UTC) - timedelta(days=1)
    used = db.scalar(
        select(func.count())
        .select_from(LLMCall)
        .where(LLMCall.user_id == user.id, LLMCall.created_at > since)
    )
    if used >= limit:
        raise HTTPException(429, "You have reached today's AI usage limit. Try again tomorrow.")
    return user


class SlidingWindow:
    """In-process limiter; enough for one instance. Use a shared store when scaling out."""

    def __init__(self, limit: int, seconds: int):
        self.limit, self.seconds = limit, seconds
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, key: str) -> bool:
        cutoff = time.monotonic() - self.seconds
        with self.lock:
            for stale in [k for k, q in self.hits.items() if q and q[-1] < cutoff]:
                del self.hits[stale]
            hits = self.hits[key]
            while hits and hits[0] < cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(time.monotonic())
            return True
