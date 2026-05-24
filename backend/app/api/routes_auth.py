from fastapi import APIRouter, Cookie, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from app.auth.oauth import validate_ews_credentials
from app.auth.crypto import create_session_token, encrypt, decrypt
from app.config import settings

router = APIRouter()

_CRED_COOKIE_MAX_AGE = 30 * 24 * 3600  # 30 days


class LoginRequest(BaseModel):
    username: str
    password: str
    # domain defaults to EWS_DOMAIN from config; user can override for multi-domain setups
    domain: str = ""


@router.post("/login")
async def login(body: LoginRequest, response: Response):
    """
    Validate Exchange credentials against the on-prem Exchange server.
    On success, issues a Fernet session token and stores encrypted credentials
    in an httpOnly cookie (never visible to JavaScript).
    """
    domain = body.domain or settings.EWS_DOMAIN
    try:
        profile = await validate_ews_credentials(
            username=body.username,
            domain=domain,
            password=body.password,
        )
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))

    user_id = profile["id"]
    session_token = create_session_token(user_id)

    # Encrypted credential cookie — only readable by the backend, never by JS
    cred_payload = f"{body.username}:{domain}:{body.password}"
    response.set_cookie(
        key="ews_credentials",
        value=encrypt(cred_payload),
        httponly=True,
        secure=settings.ENVIRONMENT != "development",
        samesite="lax",
        max_age=_CRED_COOKIE_MAX_AGE,
    )

    return {
        "session_token": session_token,
        "user_id": user_id,
        "display_name": profile.get("displayName", body.username),
        "user_email": profile.get("mail", ""),
        "expires_in": settings.SESSION_MAX_AGE,
    }


@router.post("/refresh")
async def refresh_session(ews_credentials: str = Cookie(None)):
    """
    Re-issue a session token by re-validating the credentials stored in
    the httpOnly cookie. Used when the session token expires.
    """
    if not ews_credentials:
        raise HTTPException(status_code=401, detail="No credentials cookie")
    try:
        raw = decrypt(ews_credentials)
        username, domain, password = raw.split(":", 2)
    except Exception:
        raise HTTPException(status_code=401, detail="Credentials cookie is malformed")

    try:
        profile = await validate_ews_credentials(username, domain, password)
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))

    return {
        "session_token": create_session_token(profile["id"]),
        "expires_in": settings.SESSION_MAX_AGE,
    }


@router.post("/logout")
async def logout(response: Response):
    """Clear the credentials cookie and end the session."""
    response.delete_cookie(key="ews_credentials")
    return {"message": "Logged out"}
