from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.db.models import AuthSession, InviteToken, User
from app.models.team import Team

security = HTTPBearer(auto_error=False)
SECRET_KEY = settings.secret_key.encode("utf-8")
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 12


@dataclass
class AuthenticatedUser:
    id: int
    username: str
    email: str
    full_name: str | None
    team_id: int
    team_name: str | None
    role: str
    is_active: bool


def serialize_public_role(role: str) -> str:
    return "admin" if role == "broker" else role


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("utf-8")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode((value + padding).encode("utf-8"))


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _coerce_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def get_password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt + SECRET_KEY, 240_000)
    return f"{_b64encode(salt)}${_b64encode(digest)}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        if "$" in hashed_password:
            salt_value, digest_value = hashed_password.split("$", 1)
            salt = _b64decode(salt_value)
            expected = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt + SECRET_KEY, 240_000)
            return hmac.compare_digest(_b64encode(expected), digest_value)
        legacy = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), SECRET_KEY, 120_000)
        return hmac.compare_digest(_b64encode(legacy), hashed_password)
    except Exception:
        return False


def _sign_payload(payload_bytes: bytes) -> str:
    return hmac.new(SECRET_KEY, payload_bytes, hashlib.sha256).hexdigest()


def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    expiry = _utc_now() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    payload = {**data, "exp": expiry.isoformat()}
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return f"{_b64encode(payload_bytes)}.{_sign_payload(payload_bytes)}"


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload_token, signature = token.split(".", 1)
        payload_bytes = _b64decode(payload_token)
        if not hmac.compare_digest(signature, _sign_payload(payload_bytes)):
            raise ValueError("Invalid signature")
        payload = json.loads(payload_bytes.decode("utf-8"))
        if _coerce_utc(datetime.fromisoformat(payload["exp"])) < _utc_now():
            raise ValueError("Expired")
        return payload
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication credentials", headers={"WWW-Authenticate": "Bearer"}) from exc


def token_fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_db_session(db: Session, *, user: User, token: str, expires_at: datetime) -> None:
    db.add(AuthSession(id=secrets.token_hex(24), user_id=user.id, team_id=user.team_id or 0, token_hash=token_fingerprint(token), expires_at=expires_at))
    db.commit()


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.query(User).filter(User.email == email.lower().strip()).first()


def get_team_name(db: Session, team_id: int | None) -> str | None:
    if team_id is None:
        return None
    team = db.query(Team).filter(Team.id == team_id).first()
    return team.name if team else None


def serialize_user(db: Session, user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "team_id": user.team_id,
        "team_name": get_team_name(db, user.team_id),
        "role": serialize_public_role(user.role),
        "is_active": bool(user.is_active),
    }


def serialize_authenticated_user(user: AuthenticatedUser) -> dict[str, Any]:
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "team_id": user.team_id,
        "team_name": user.team_name,
        "role": serialize_public_role(user.role),
        "is_active": bool(user.is_active),
    }


def get_authenticated_user_from_token(db: Session, token: str) -> AuthenticatedUser:
    payload = decode_access_token(token)
    user = get_user_by_email(db, str(payload.get("email", "")))
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User session is invalid", headers={"WWW-Authenticate": "Bearer"})
    session = db.query(AuthSession).filter(AuthSession.user_id == user.id, AuthSession.token_hash == token_fingerprint(token), AuthSession.revoked_at.is_(None)).order_by(AuthSession.created_at.desc()).first()
    if session is None or _coerce_utc(session.expires_at) < _utc_now():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User session expired", headers={"WWW-Authenticate": "Bearer"})
    return AuthenticatedUser(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        team_id=user.team_id or 0,
        team_name=get_team_name(db, user.team_id),
        role=user.role,
        is_active=bool(user.is_active),
    )


def revoke_token(db: Session, token: str) -> None:
    session = db.query(AuthSession).filter(AuthSession.token_hash == token_fingerprint(token), AuthSession.revoked_at.is_(None)).first()
    if session is not None:
        session.revoked_at = datetime.now(timezone.utc)
        db.commit()


def require_current_user(request: Request) -> AuthenticatedUser:
    user = getattr(request.state, "current_user", None)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return user


def require_roles(*roles: str):
    def dependency(request: Request) -> AuthenticatedUser:
        user = require_current_user(request)
        normalized = {"broker" if role == "admin" else role for role in roles}
        current_role = "broker" if user.role == "admin" else user.role
        if current_role not in normalized:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return dependency


def get_current_user_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: Session = Depends(get_db),
) -> AuthenticatedUser | None:
    if credentials is None:
        return None
    return get_authenticated_user_from_token(db, credentials.credentials)


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(security), db: Session = Depends(get_db)) -> AuthenticatedUser | None:
    return get_current_user_optional(credentials, db)


def create_invite_token(db: Session, *, team_id: int, email: str, role: str, invited_by_user_id: int, notes: str | None = None) -> tuple[InviteToken, str]:
    raw_token = secrets.token_urlsafe(32)
    invite = InviteToken(
        id=secrets.token_hex(24),
        team_id=team_id,
        email=email.lower().strip(),
        role=role,
        invited_by_user_id=invited_by_user_id,
        token_hash=token_fingerprint(raw_token),
        expires_at=_utc_now() + timedelta(days=7),
        notes=notes,
    )
    db.add(invite)
    db.commit()
    db.refresh(invite)
    return invite, raw_token


def get_invite_by_raw_token(db: Session, raw_token: str) -> InviteToken | None:
    invite = db.query(InviteToken).filter(InviteToken.token_hash == token_fingerprint(raw_token)).first()
    if invite is None or _coerce_utc(invite.expires_at) < _utc_now():
        return None
    return invite
