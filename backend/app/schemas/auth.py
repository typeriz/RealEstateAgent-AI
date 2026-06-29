from pydantic import BaseModel, Field
from typing import Optional, Literal

class LoginRequest(BaseModel):
    email: str
    password: str

class AuthUserResponse(BaseModel):
    id: int
    username: str
    full_name: str | None = None
    email: str
    team_id: int | None = None
    team_name: str | None = None
    role: Literal["admin", "broker", "team_lead", "agent"] = "agent"
    is_active: bool = True

class LoginResponse(BaseModel):
    access_token: str
    token_type: str
    user: AuthUserResponse

class UserCreate(BaseModel):
    username: str
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    email: str
    password: str
    team_name: str | None = Field(default=None, min_length=2, max_length=200)
    role: Literal["admin", "broker", "team_lead", "agent"] = "admin"

class SetupStatusResponse(BaseModel):
    needs_setup: bool

class OwnerSetupRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=100)
    full_name: str = Field(..., min_length=2, max_length=200)
    email: str
    password: str = Field(..., min_length=8, max_length=200)
    team_name: str | None = Field(default=None, min_length=2, max_length=200)

class InviteCreateRequest(BaseModel):
    email: str
    role: Literal["team_lead", "agent"] = "agent"
    notes: str | None = None

class InviteAcceptRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=200)
    username: str = Field(..., min_length=2, max_length=100)
    password: str = Field(..., min_length=8, max_length=200)

class InviteResponse(BaseModel):
    id: str
    email: str
    role: Literal["team_lead", "agent"]
    team_id: int
    team_name: str | None = None
    invite_url: str
    expires_at: str
    status: str

class AuthSessionResponse(BaseModel):
    authenticated: bool
    user: AuthUserResponse | None = None
