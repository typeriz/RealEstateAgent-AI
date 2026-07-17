from __future__ import annotations

import re
import hmac
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import log_login_failure, log_login_success, log_user_registration
from app.core.auth import (
    create_access_token,
    create_db_session,
    create_invite_token,
    get_invite_by_raw_token,
    get_password_hash,
    require_current_user,
    require_roles,
    revoke_token,
    serialize_authenticated_user,
    serialize_user,
    verify_password,
)
from app.core.config import settings
from app.core.database import get_db
from app.core.product_mode import ensure_multi_user_enabled
from app.db.models import User
from app.models.team import Team
from app.schemas.auth import (
    AuthSessionResponse,
    InviteAcceptRequest,
    InviteCreateRequest,
    InviteResponse,
    LoginRequest,
    LoginResponse,
    OwnerSetupRequest,
    SetupStatusResponse,
    UserCreate,
)
from app.services.billing import PLAN_FREE, PLAN_POWER_AGENT, PLAN_TEAM_BROKER, initialize_team_billing
from app.services.team_control import create_agent_user

router = APIRouter(prefix="/auth", tags=["authentication"])
OWNER_SETUP_LOCK_ID = 738_190_421


def _workspace_slug(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return normalized or "local-workspace"


def _unique_workspace_slug(db: Session, base_name: str) -> str:
    base_slug = _workspace_slug(base_name)
    slug = base_slug
    suffix = 2
    while db.query(Team).filter(Team.slug == slug).first() is not None:
        slug = f"{base_slug}-{suffix}"
        suffix += 1
    return slug


def _first_available_team(db: Session) -> Team | None:
    return db.query(Team).order_by(Team.id.asc()).first()


def _create_session_response(db: Session, user: User) -> LoginResponse:
    access_token = create_access_token({"email": user.email, "team_id": user.team_id, "role": user.role})
    create_db_session(db, user=user, token=access_token, expires_at=datetime.now(timezone.utc) + timedelta(hours=12))
    return LoginResponse(access_token=access_token, token_type="bearer", user=serialize_user(db, user))


def _is_trusted_local_host(host: str) -> bool:
    host = host.strip().strip("[]").lower()
    if host in {"localhost", "127.0.0.1", "::1", "testclient"}:
        return True
    try:
        address = ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_private or address.is_link_local or address.is_reserved


def _is_local_development_request(request: Request) -> bool:
    if not settings.is_development:
        return False
    host = request.client.host if request.client else ""
    return _is_trusted_local_host(host)


def _require_owner_setup_authorized(request: Request, provided_token: str | None) -> None:
    expected = (settings.setup_token or "").strip()
    if expected:
        candidate = (provided_token or "").strip()
        if not candidate or not hmac.compare_digest(candidate, expected):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid setup token")
        return
    if _is_local_development_request(request):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Owner setup requires SETUP_TOKEN outside local development.",
    )


def _acquire_owner_setup_lock(db: Session) -> None:
    bind = db.get_bind()
    if bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": OWNER_SETUP_LOCK_ID})


@router.get("/setup/status", response_model=SetupStatusResponse)
def setup_status(db: Session = Depends(get_db)):
    return SetupStatusResponse(needs_setup=db.query(User).count() == 0)


@router.post("/setup/owner", response_model=LoginResponse)
def setup_owner(
    request: OwnerSetupRequest,
    http_request: Request,
    x_setup_token: str | None = Header(default=None, alias="X-Setup-Token"),
    db: Session = Depends(get_db),
):
    _require_owner_setup_authorized(http_request, x_setup_token)
    try:
        _acquire_owner_setup_lock(db)
        if db.query(User).count() > 0:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Owner setup has already been completed.")

        team_name = (request.team_name or f"{request.full_name}'s Workspace").strip()
        team = _first_available_team(db)
        if team is None:
            team = Team(name=team_name, slug=_unique_workspace_slug(db, team_name), brand_label=team_name)
            db.add(team)
            db.flush()
        else:
            team.name = team_name
            team.brand_label = team_name
            db.flush()

        user = User(
            username=request.username.strip().lower(),
            full_name=request.full_name.strip(),
            email=request.email.lower().strip(),
            team_id=team.id,
            role="broker",
            hashed_password=get_password_hash(request.password),
            is_active=True,
            is_superuser=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        if db.query(User).count() > 0:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Owner setup has already been completed.") from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Owner account could not be created.") from exc

    create_agent_user(db, team.id, name=user.full_name or user.username, email=user.email, role="admin")
    initialize_team_billing(db, team.id, plan_type=PLAN_POWER_AGENT if settings.single_user_mode else PLAN_FREE)
    log_user_registration(user.id, user.username)
    return _create_session_response(db, user)


@router.post("/login", response_model=LoginResponse)
def login(request: LoginRequest, http_request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == request.email.lower().strip()).first()
    if not user or not verify_password(request.password, user.hashed_password):
        client_host = http_request.client.host if http_request.client else "unknown"
        log_login_failure(request.email, client_host)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials", headers={"WWW-Authenticate": "Bearer"})
    log_login_success(user.id, user.username)
    return _create_session_response(db, user)


@router.post("/register", response_model=LoginResponse)
def register(request: UserCreate, db: Session = Depends(get_db)):
    ensure_multi_user_enabled()
    existing_user = db.query(User).filter((User.username == request.username) | (User.email == request.email.lower().strip())).first()
    if existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username or email already exists")
    team = Team(name=request.team_name or f"{request.full_name or request.username}'s Team", slug=f"{request.username.lower()}-team", brand_label=request.team_name or "Broker Team")
    db.add(team)
    db.commit()
    db.refresh(team)
    user = User(
        username=request.username,
        full_name=request.full_name,
        email=request.email.lower().strip(),
        team_id=team.id,
        role="broker" if request.role in {"admin", "broker"} else request.role,
        hashed_password=get_password_hash(request.password),
        is_active=True,
        is_superuser=request.role in {"admin", "broker"},
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    initialize_team_billing(db, team.id, plan_type=PLAN_FREE)
    log_user_registration(user.id, user.username)
    access_token = create_access_token({"email": user.email, "team_id": user.team_id, "role": user.role})
    create_db_session(db, user=user, token=access_token, expires_at=datetime.now(timezone.utc) + timedelta(hours=12))
    return LoginResponse(access_token=access_token, token_type="bearer", user=serialize_user(db, user))


@router.get("/me", response_model=AuthSessionResponse)
def me(current_user=Depends(require_current_user)):
    return AuthSessionResponse(authenticated=True, user=serialize_authenticated_user(current_user))


@router.post("/logout")
def logout(request: Request, current_user=Depends(require_current_user), db: Session = Depends(get_db)):
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        revoke_token(db, auth_header[7:])
    return {"ok": True}


@router.post("/invites", response_model=InviteResponse)
def create_invite(
    request: InviteCreateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("broker", "team_lead")),
):
    ensure_multi_user_enabled()
    invite, raw_token = create_invite_token(
        db,
        team_id=current_user.team_id,
        email=request.email,
        role=request.role,
        invited_by_user_id=current_user.id,
        notes=request.notes,
    )
    team = db.query(Team).filter(Team.id == current_user.team_id).first()
    return InviteResponse(
        id=invite.id,
        email=invite.email,
        role=invite.role,
        team_id=invite.team_id,
        team_name=team.name if team else None,
        invite_url=f"{settings.frontend_base_url}/invite/{raw_token}",
        expires_at=invite.expires_at.isoformat(),
        status=invite.status,
    )


@router.get("/invites/{token}", response_model=InviteResponse)
def get_invite(token: str, db: Session = Depends(get_db)):
    ensure_multi_user_enabled()
    invite = get_invite_by_raw_token(db, token)
    if invite is None:
        raise HTTPException(status_code=404, detail="Invite not found")
    team = db.query(Team).filter(Team.id == invite.team_id).first()
    return InviteResponse(
        id=invite.id,
        email=invite.email,
        role=invite.role,
        team_id=invite.team_id,
        team_name=team.name if team else None,
        invite_url=f"{settings.frontend_base_url}/invite/{token}",
        expires_at=invite.expires_at.isoformat(),
        status=invite.status,
    )


@router.post("/invites/{token}/accept", response_model=LoginResponse)
def accept_invite(token: str, request: InviteAcceptRequest, db: Session = Depends(get_db)):
    ensure_multi_user_enabled()
    invite = get_invite_by_raw_token(db, token)
    if invite is None or invite.status != "pending":
        raise HTTPException(status_code=404, detail="Invite not found")
    if db.query(User).filter((User.username == request.username) | (User.email == invite.email)).first():
        raise HTTPException(status_code=400, detail="A user already exists for this invite")
    user = User(
        username=request.username,
        full_name=request.full_name,
        email=invite.email,
        team_id=invite.team_id,
        role=invite.role,
        invited_by_user_id=invite.invited_by_user_id,
        hashed_password=get_password_hash(request.password),
        is_active=True,
    )
    invite.status = "accepted"
    invite.accepted_at = datetime.now(timezone.utc)
    db.add(user)
    db.commit()
    db.refresh(user)
    initialize_team_billing(db, invite.team_id, plan_type=PLAN_TEAM_BROKER if invite.role in {"team_lead", "agent"} else PLAN_FREE)
    access_token = create_access_token({"email": user.email, "team_id": user.team_id, "role": user.role})
    create_db_session(db, user=user, token=access_token, expires_at=datetime.now(timezone.utc) + timedelta(hours=12))
    return LoginResponse(access_token=access_token, token_type="bearer", user=serialize_user(db, user))
