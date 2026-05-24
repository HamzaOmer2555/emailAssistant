import base64
import hashlib
import time

from cryptography.fernet import Fernet

from app.config import settings


def _get_fernet() -> Fernet:
    key = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(value: str) -> str:
    return _get_fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return _get_fernet().decrypt(value.encode()).decode()


def create_session_token(user_id: str) -> str:
    """Create a Fernet-encrypted session token embedding the user_id and issue timestamp."""
    payload = f"session:{user_id}:{int(time.time())}"
    return encrypt(payload)


def verify_session_token(token: str, user_id: str, max_age: int) -> bool:
    """Return True if the token is authentic, belongs to user_id, and is not expired."""
    try:
        payload = decrypt(token)
        prefix, token_user_id, timestamp = payload.split(":", 2)
        if prefix != "session":
            return False
        if token_user_id != user_id:
            return False
        if int(time.time()) - int(timestamp) > max_age:
            return False
        return True
    except Exception:
        return False
