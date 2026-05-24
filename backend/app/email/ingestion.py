import re
from typing import List, Dict, Any
from langchain.schema import Document
from langchain.text_splitter import RecursiveCharacterTextSplitter


def clean_email_body(raw_body: str) -> str:
    """Strip HTML tags, excess whitespace, and email signatures."""
    # Remove HTML
    text = re.sub(r"<[^>]+>", " ", raw_body)
    # Remove excess whitespace
    text = re.sub(r"\s+", " ", text).strip()
    # Remove common email footers (basic heuristic)
    for marker in ["--", "________________________________", "From:", "Sent:"]:
        if marker in text:
            text = text[: text.index(marker)].strip()
    return text


def email_to_documents(emails: List[Dict[str, Any]]) -> List[Document]:
    """
    Convert raw Graph API email objects into LangChain Documents.
    Each document carries metadata for time-window filtering.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=800,
        chunk_overlap=100,
        separators=["\n\n", "\n", ". ", " "],
    )

    documents = []
    for email in emails:
        body_raw = email.get("body", {}).get("content", email.get("bodyPreview", ""))
        body_clean = clean_email_body(body_raw)

        if not body_clean.strip():
            continue

        metadata = {
            "email_id": email.get("id", ""),
            "subject": email.get("subject", "(No Subject)"),
            "from_email": email.get("from", {}).get("emailAddress", {}).get("address", ""),
            "from_name": email.get("from", {}).get("emailAddress", {}).get("name", ""),
            "received_at": email.get("receivedDateTime", ""),
            "conversation_id": email.get("conversationId", ""),
            # Unix timestamp for numeric range filtering in Qdrant
            "received_ts": _iso_to_ts(email.get("receivedDateTime", "")),
        }

        full_text = (
            f"Subject: {metadata['subject']}\n"
            f"From: {metadata['from_name']} <{metadata['from_email']}>\n"
            f"Date: {metadata['received_at']}\n\n"
            f"{body_clean}"
        )

        chunks = splitter.create_documents([full_text], metadatas=[metadata])
        documents.extend(chunks)

    return documents


def _iso_to_ts(iso_str: str) -> int:
    """Convert ISO 8601 datetime string to Unix timestamp."""
    from datetime import datetime, timezone
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return int(dt.timestamp())
    except Exception:
        return 0
