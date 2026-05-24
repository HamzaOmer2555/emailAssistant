from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth.dependencies import get_verified_user
from app.rag.vector_store import UserVectorStore
from app.rag.chain import run_rag_query, run_summarization
from app.rag.time_parser import extract_days_from_query

router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    days_filter: Optional[int] = None  # e.g., 7 = only search last 7 days


class SummarizeRequest(BaseModel):
    days: int = 7
    language: str = "auto"  # "en", "ar", or "auto"


@router.post("/query")
async def chat_query(
    body: ChatRequest,
    user: dict = Depends(get_verified_user),
):
    """
    Answer a user's question about their inbox using RAG.
    Token is verified against Graph API before query is run.
    """
    store = UserVectorStore(user_id=user["user_id"])

    # Auto-detect a time window from natural language if the UI didn't set one
    effective_days_filter = body.days_filter or extract_days_from_query(body.message)

    results = store.search(
        query=body.message,
        top_k=12,
        days_filter=effective_days_filter,
    )

    answer = await run_rag_query(
        query=body.message,
        retrieved_results=results,
    )

    return {
        "answer": answer,
        "sources_used": len(results),
        "sources": [
            {
                "subject": r["subject"],
                "from_name": r["from_name"],
                "received_at": r["received_at"],
                "relevance_score": round(r["score"], 3),
            }
            for r in results[:5]
        ],
    }


@router.post("/summarize")
async def summarize_inbox(
    body: SummarizeRequest,
    user: dict = Depends(get_verified_user),
):
    """
    Generate a summary of all emails in the specified time window.
    """
    if body.days > 30:
        raise HTTPException(status_code=400, detail="Maximum window is 30 days")

    store = UserVectorStore(user_id=user["user_id"])
    email_chunks = store.get_all_for_window(days=body.days)

    if not email_chunks:
        return {
            "summary": "No emails found in the specified time period.",
            "email_count": 0,
        }

    summary = await run_summarization(
        email_chunks=email_chunks,
        days=body.days,
        language=body.language,
    )

    return {
        "summary": summary,
        "email_count": len(email_chunks),
        "days": body.days,
    }
