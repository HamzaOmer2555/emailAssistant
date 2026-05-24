from fastapi import Cookie, Header, HTTPException

from app.auth.crypto import decrypt, verify_session_token
from app.config import settings


async def get_verified_user(
    authorization: str = Header(...),
    x_user_id: str = Header(...),
    ews_credentials: str = Cookie(None),
) -> dict:
    """
    FastAPI dependency — verifies the Fernet session token from the
    Authorization header, then decrypts the EWS credentials from the
    httpOnly cookie for use in downstream Exchange operations.
    Raises 401 if the session is invalid/expired or the cookie is missing.
    """
    if not ews_credentials:
        raise HTTPException(
            status_code=401,
            detail="No credentials cookie — please log in again",
        )

    token = authorization.removeprefix("Bearer ")
    if not verify_session_token(token, x_user_id, settings.SESSION_MAX_AGE):
        raise HTTPException(
            status_code=401,
            detail="Session expired or invalid — please log in again",
        )

    try:
        raw = decrypt(ews_credentials)
        username, domain, password = raw.split(":", 2)
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Credentials cookie is malformed — please log in again",
        )

    return {
        "user_id": x_user_id,
        "username": username,
        "domain": domain,
        "password": password,
    }
