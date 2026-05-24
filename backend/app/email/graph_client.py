import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from exchangelib import Account, Configuration, Credentials, DELEGATE, NTLM
from exchangelib.errors import UnauthorizedError

from app.config import settings


def _apply_ssl_settings() -> None:
    """Disable SSL verification for internal servers with self-signed certificates."""
    if not settings.EWS_VERIFY_SSL:
        from exchangelib.protocol import BaseProtocol  # noqa: PLC0415
        from exchangelib.transport import NoVerifyHTTPAdapter  # noqa: PLC0415
        BaseProtocol.HTTP_ADAPTER_CLS = NoVerifyHTTPAdapter


class EWSEmailClient:
    """
    Fetches emails from an on-premises Exchange server via EWS + NTLM auth.
    Each instance is scoped to a single user's credentials.
    Exchangelib is synchronous; all blocking calls are run in a thread pool.
    """

    def __init__(self, username: str, domain: str, password: str):
        _apply_ssl_settings()
        domain_prefix = f"{domain}\\" if domain else ""
        self._credentials = Credentials(
            username=f"{domain_prefix}{username}",
            password=password,
        )
        self._username = username

    def _make_account(self) -> Account:
        config = Configuration(
            server=settings.EWS_SERVER,
            credentials=self._credentials,
            auth_type=NTLM,
        )
        smtp = f"{self._username}@{settings.EWS_EMAIL_DOMAIN}"
        return Account(
            primary_smtp_address=smtp,
            config=config,
            access_type=DELEGATE,
            autodiscover=False,
        )

    # ── Synchronous helpers (executed in thread pool) ─────────────────────

    def _validate_credentials_sync(self) -> Dict[str, Any]:
        """Trigger a lightweight GetFolder call to confirm credentials are valid."""
        try:
            account = self._make_account()
            # inbox.total_count issues a GetFolder request — cheapest auth check
            _ = account.inbox.total_count
            return {
                "id": self._username,
                "displayName": self._username,
                "mail": f"{self._username}@{settings.EWS_EMAIL_DOMAIN}",
            }
        except UnauthorizedError:
            raise ValueError("Invalid Exchange credentials")
        except Exception as exc:
            raise ValueError(f"Exchange connection error: {exc}")

    def _fetch_emails_sync(
        self,
        days: int,
        folder: str,
        max_emails: int,
    ) -> List[Dict[str, Any]]:
        account = self._make_account()
        since = datetime.now(timezone.utc) - timedelta(days=days)

        folder_map = {
            "inbox": account.inbox,
            "sentitems": account.sent,
            "drafts": account.drafts,
        }
        mail_folder = folder_map.get(folder, account.inbox)

        items = (
            mail_folder
            .filter(datetime_received__gte=since)
            .order_by("-datetime_received")
        )[:max_emails]

        emails = []
        for item in items:
            sender_name = ""
            sender_email = ""
            if item.sender:
                sender_name = getattr(item.sender, "name", "") or ""
                sender_email = getattr(item.sender, "email_address", "") or ""

            # Prefer plain-text body; fall back to HTML (ingestion.py strips HTML tags)
            body_content = ""
            if getattr(item, "text_body", None):
                body_content = str(item.text_body)
            elif getattr(item, "body", None):
                body_content = str(item.body)

            received_str = (
                item.datetime_received.isoformat()
                if item.datetime_received
                else ""
            )

            # Normalise to the same dict shape as the previous Graph API client
            # so ingestion.py requires zero changes.
            conv_id = ""
            if item.conversation_id:
                conv_id = getattr(item.conversation_id, "id", str(item.conversation_id))

            emails.append({
                "id": item.id or "",
                "subject": item.subject or "(No Subject)",
                "from": {
                    "emailAddress": {
                        "name": sender_name,
                        "address": sender_email,
                    }
                },
                "receivedDateTime": received_str,
                "body": {"content": body_content, "contentType": "text"},
                "bodyPreview": body_content[:500],
                "conversationId": conv_id,
            })

        return emails

    # ── Async public API ──────────────────────────────────────────────────

    async def validate_credentials(self) -> Dict[str, Any]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._validate_credentials_sync)

    async def fetch_emails(
        self,
        days: int = 7,
        folder: str = "inbox",
        max_emails: int = 500,
    ) -> List[Dict[str, Any]]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self._fetch_emails_sync, days, folder, max_emails
        )
