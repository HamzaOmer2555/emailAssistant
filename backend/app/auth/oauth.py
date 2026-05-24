"""
EWS credential validation — replaces the previous MSAL / Azure AD OAuth flow.

Validates user credentials against the on-prem Exchange server and returns a
standardised user-profile dict that the rest of the application consumes.
"""
from app.email.graph_client import EWSEmailClient


async def validate_ews_credentials(
    username: str,
    domain: str,
    password: str,
) -> dict:
    """
    Attempt a lightweight EWS connection to verify credentials.
    Returns a user profile dict on success, raises ValueError on failure.
    """
    client = EWSEmailClient(username=username, domain=domain, password=password)
    return await client.validate_credentials()
