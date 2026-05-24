from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth.dependencies import get_verified_user
from app.email.graph_client import EWSEmailClient
from app.email.ingestion import email_to_documents
from app.rag.vector_store import UserVectorStore

router = APIRouter()


class SyncRequest(BaseModel):
    days: int = 7
    folder: str = "inbox"


@router.post("/sync")
async def sync_emails(
    body: SyncRequest,
    user: dict = Depends(get_verified_user),
):
    """
    Fetch user's emails and index them into their personal vector store.
    Token is verified against Graph API before any data is touched.
    """
    try:
        ews = EWSEmailClient(
            username=user["username"],
            domain=user["domain"],
            password=user["password"],
        )
        emails = await ews.fetch_emails(days=body.days, folder=body.folder)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Exchange error: {e}")

    documents = email_to_documents(emails)

    store = UserVectorStore(user_id=user["user_id"])
    indexed_count = store.upsert_documents(documents)

    return {
        "emails_fetched": len(emails),
        "chunks_indexed": indexed_count,
        "days_synced": body.days,
    }


@router.get("/status")
async def sync_status(user: dict = Depends(get_verified_user)):
    """Check if the user's inbox has been synced."""
    from qdrant_client import QdrantClient
    from app.config import settings
    from app.rag.vector_store import COLLECTION_PREFIX, _hash_user_id

    client = QdrantClient(host=settings.QDRANT_HOST, port=settings.QDRANT_PORT)
    collection_name = f"{COLLECTION_PREFIX}{_hash_user_id(user['user_id'])}"

    try:
        info = client.get_collection(collection_name)
        return {"synced": True, "chunk_count": info.points_count}
    except Exception:
        return {"synced": False, "chunk_count": 0}


@router.delete("/data")
async def delete_user_data(user: dict = Depends(get_verified_user)):
    """Permanently delete all indexed email data for this user (GDPR/offboarding)."""
    store = UserVectorStore(user_id=user["user_id"])
    store.delete_collection()
    return {"message": "All email data deleted for this user"}
