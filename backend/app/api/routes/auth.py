from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from typing import Dict

from app.core.auth import get_password_hash, verify_password, create_access_token
from app.core.database import get_db
from app.db.models import User
from app.schemas.auth import LoginRequest, LoginResponse, UserCreate
from app.core.audit import log_login_success, log_login_failure, log_user_registration

router = APIRouter(prefix="/auth", tags=["authentication"])

@router.post("/login", response_model=LoginResponse)
def login(request: LoginRequest, http_request: Request, db: Session = Depends(get_db)):
    """
    Authenticate a user and return a JWT access token.
    """
    # Find user in database
    user = db.query(User).filter(User.username == request.username).first()

    # Check if user exists and password is correct
    if not user or not verify_password(request.password, user.hashed_password):
        # Log failed login attempt
        client_host = http_request.client.host if http_request.client else "unknown"
        log_login_failure(request.username, client_host)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Log successful login
    log_login_success(user.id, user.username)

    # Create access token for authenticated user
    access_token = create_access_token(
        data={"user_id": user.id, "username": user.username}
    )
    return LoginResponse(access_token=access_token, token_type="bearer")

@router.post("/register", response_model=LoginResponse)
def register(request: UserCreate, db: Session = Depends(get_db)):
    """
    Register a new user.
    """
    # Check if username or email already exists
    existing_user = db.query(User).filter(
        (User.username == request.username) | (User.email == request.email)
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email already exists"
        )

    # Hash the password
    hashed_password = get_password_hash(request.password)

    # Create new user
    user = User(
        username=request.username,
        email=request.email,
        hashed_password=hashed_password
    )

    # Add to database
    db.add(user)
    db.commit()
    db.refresh(user)

    # Log user registration
    log_user_registration(user.id, user.username)

    # Create access token for the new user
    access_token = create_access_token(
        data={"user_id": user.id, "username": user.username}
    )
    return LoginResponse(access_token=access_token, token_type="bearer")
