from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import Money, ORMModel


class SignupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.]+$")
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    username: str = Field(description="Username or email")
    password: str


class UserOut(ORMModel):
    id: int
    username: str
    email: str
    cash_balance: Money
    is_admin: bool
    is_demo: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
