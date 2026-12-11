"""Signup, login and "who am I"."""

from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.deps import CurrentUser, SessionDep
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.schemas.auth import LoginRequest, SignupRequest, TokenResponse, UserOut
from app.services.leaderboard import UserBook, leaderboard

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def signup(body: SignupRequest, session: SessionDep) -> TokenResponse:
    """Create an account with the $10,000 virtual starting wallet and log in."""
    username, email = body.username.strip(), body.email.lower()
    taken = await session.scalar(
        select(User.id).where(or_(func.lower(User.username) == username.lower(), func.lower(User.email) == email))
    )
    if taken:
        raise HTTPException(status.HTTP_409_CONFLICT, "That username or email is already registered.")
    await session.commit()
    try:
        async with session.begin():
            user = User(username=username, email=email, hashed_password=hash_password(body.password),
                        cash_balance=Decimal(settings.starting_cash))
            session.add(user)
            await session.flush()
    except IntegrityError as exc:  # two signups raced for the same name
        raise HTTPException(status.HTTP_409_CONFLICT, "That username or email is already registered.") from exc
    leaderboard.upsert_user(UserBook(user.id, user.username, Decimal(user.cash_balance)))
    await session.refresh(user)
    return TokenResponse(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, session: SessionDep) -> TokenResponse:
    ident = body.username.strip().lower()
    user = await session.scalar(select(User).where(or_(func.lower(User.username) == ident, func.lower(User.email) == ident)))
    if user is None or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect username or password.")
    return TokenResponse(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> User:
    return user
