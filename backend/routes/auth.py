"""
Authentication & persistent user location preference endpoints for WANDER-AI.

Exposes:
- POST /auth/signup
- POST /auth/login
- POST /auth/logout
- GET  /auth/me
- PUT  /auth/me/location
"""

from typing import Literal, Optional

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field

from services.auth_db import SESSION_TTL_DAYS, AuthDatabase, get_auth_db

router = APIRouter(prefix="/auth", tags=["Authentication & User Preferences"])
SESSION_COOKIE_NAME = "wander_ai_session"


class SignupRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)


class UpdateUserLocationRequest(BaseModel):
    origin_label: Optional[str] = Field(default=None, max_length=160)
    latitude: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    is_verified: bool = False
    source: Literal["gps", "manual", "skipped"] = "manual"
    onboarding_completed: bool = True


class UpdateCrowdConsentRequest(BaseModel):
    status: Literal["unset", "accepted", "declined"]


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=SESSION_TTL_DAYS * 86400,
    )


def _extract_bearer(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(status_code=401, detail="Invalid authorization header.")
    return parts[1].strip()


def require_current_user(
    wander_ai_session: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
    db: AuthDatabase = Depends(get_auth_db),
) -> tuple[dict, str]:
    token = _extract_bearer(authorization) or (
        wander_ai_session.strip() if wander_ai_session else None
    )
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required.")
    user = db.get_user_by_token(token)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired session.")
    return user, token


@router.post("/signup")
def signup(
    payload: SignupRequest,
    response: Response,
    db: AuthDatabase = Depends(get_auth_db),
) -> dict:
    try:
        user = db.create_user(
            email=payload.email,
            full_name=payload.full_name,
            password=payload.password,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    token = db.create_session(user["id"])
    _set_session_cookie(response, token)
    return {"token": token, "session_active": True, "user": user}


@router.post("/login")
def login(
    payload: LoginRequest,
    response: Response,
    db: AuthDatabase = Depends(get_auth_db),
) -> dict:
    try:
        user = db.authenticate_user(email=payload.email, password=payload.password)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    token = db.create_session(user["id"])
    _set_session_cookie(response, token)
    return {"token": token, "session_active": True, "user": user}


@router.post("/logout")
def logout(
    response: Response,
    wander_ai_session: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
    db: AuthDatabase = Depends(get_auth_db),
) -> dict:
    bearer_tok = None
    if authorization and authorization.strip().lower().startswith("bearer "):
        bearer_tok = authorization.strip().split(" ", 1)[1].strip()
    token = bearer_tok or (wander_ai_session.strip() if wander_ai_session else None)
    revoked = db.revoke_session(token) if token else False
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"logged_out": True, "session_revoked": revoked}


@router.get("/me")
def get_me(auth: tuple[dict, str] = Depends(require_current_user)) -> dict:
    user, _ = auth
    return {"user": user}


@router.put("/me/location")
def update_my_location(
    payload: UpdateUserLocationRequest,
    auth: tuple[dict, str] = Depends(require_current_user),
    db: AuthDatabase = Depends(get_auth_db),
) -> dict:
    user, _ = auth
    updated = db.update_user_location(
        user_id=user["id"],
        origin_label=payload.origin_label,
        latitude=payload.latitude,
        longitude=payload.longitude,
        is_verified=payload.is_verified,
        source=payload.source,
        onboarding_completed=payload.onboarding_completed,
    )
    return {"user": updated}


@router.put("/me/crowd-consent")
def update_my_crowd_consent(
    payload: UpdateCrowdConsentRequest,
    auth: tuple[dict, str] = Depends(require_current_user),
    db: AuthDatabase = Depends(get_auth_db),
) -> dict:
    user, _ = auth
    updated = db.update_crowd_consent(user_id=user["id"], status=payload.status)
    return {"user": updated}
