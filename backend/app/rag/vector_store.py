import uuid
import hashlib
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional

from qdrant_client import QdrantClient, models
from qdrant_client.models import (
    Distance, VectorParams, PointStruct,
    Filter, FieldCondition, Range,
)
from langchain.schema import Document

from app.rag.embedder import embedder
from app.config import settings

COLLECTION_PREFIX = "user_emails_"


class UserVectorStore:
    """
    Per-user Qdrant collection. Each user's emails are stored in an isolated
    collection named 'user_emails_<hashed_user_id>'. No cross-user access is
    possible at the vector store layer.
    """

    def __init__(self, user_id: str):
        self.client = QdrantClient(
            host=settings.QDRANT_HOST,
            port=settings.QDRANT_PORT,
        )
        # Hash user_id to keep collection names safe and opaque
        self.collection_name = f"{COLLECTION_PREFIX}{_hash_user_id(user_id)}"
        self._ensure_collection()

    def _ensure_collection(self):
        """Create collection if it doesn't exist."""
        existing = [c.name for c in self.client.get_collections().collections]
        if self.collection_name not in existing:
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=embedder.dimension,
                    distance=Distance.COSINE,
                ),
            )
            # Create payload indexes for time-window filtering
            self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name="received_ts",
                field_schema=models.PayloadSchemaType.INTEGER,
            )
            self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name="email_id",
                field_schema=models.PayloadSchemaType.KEYWORD,
            )

    def upsert_documents(self, documents: List[Document]) -> int:
        """Embed and upsert documents into this user's collection."""
        texts = [doc.page_content for doc in documents]
        embeddings = embedder.embed_texts(texts)

        points = [
            PointStruct(
                id=str(uuid.uuid4()),
                vector=embedding,
                payload={**doc.metadata, "text": doc.page_content},
            )
            for doc, embedding in zip(documents, embeddings)
        ]

        # Upsert in batches of 100
        batch_size = 100
        for i in range(0, len(points), batch_size):
            self.client.upsert(
                collection_name=self.collection_name,
                points=points[i : i + batch_size],
            )

        return len(points)

    def search(
        self,
        query: str,
        top_k: int = 10,
        days_filter: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Semantic search with optional time-window filter.

        Args:
            query: User's question (Arabic or English)
            top_k: Number of results to return
            days_filter: If set, only return emails from the last N days

        Returns:
            List of dicts with text and metadata
        """
        query_vector = embedder.embed_query(query)

        search_filter = None
        if days_filter:
            since_ts = int(
                (datetime.now(timezone.utc) - timedelta(days=days_filter)).timestamp()
            )
            search_filter = Filter(
                must=[
                    FieldCondition(
                        key="received_ts",
                        range=Range(gte=since_ts),
                    )
                ]
            )

        results = self.client.search(
            collection_name=self.collection_name,
            query_vector=query_vector,
            limit=top_k,
            query_filter=search_filter,
            with_payload=True,
        )

        return [
            {
                "text": r.payload.get("text", ""),
                "subject": r.payload.get("subject", ""),
                "from_name": r.payload.get("from_name", ""),
                "from_email": r.payload.get("from_email", ""),
                "received_at": r.payload.get("received_at", ""),
                "score": r.score,
            }
            for r in results
        ]

    def get_all_for_window(self, days: int) -> List[Dict[str, Any]]:
        """
        Retrieve all email chunks within a time window (for summarization).
        Uses scrolling to handle large result sets.
        """
        since_ts = int(
            (datetime.now(timezone.utc) - timedelta(days=days)).timestamp()
        )

        results = []
        offset = None

        while True:
            scroll_result = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=Filter(
                    must=[
                        FieldCondition(
                            key="received_ts",
                            range=Range(gte=since_ts),
                        )
                    ]
                ),
                limit=200,
                offset=offset,
                with_payload=True,
            )
            records, next_offset = scroll_result
            results.extend(records)

            if next_offset is None:
                break
            offset = next_offset

        return [
            {
                "text": r.payload.get("text", ""),
                "subject": r.payload.get("subject", ""),
                "from_name": r.payload.get("from_name", ""),
                "received_at": r.payload.get("received_at", ""),
            }
            for r in results
        ]

    def delete_collection(self):
        """Wipe this user's data entirely (for GDPR/offboarding)."""
        self.client.delete_collection(self.collection_name)


def _hash_user_id(user_id: str) -> str:
    """One-way hash of user ID for opaque collection naming."""
    return hashlib.sha256(user_id.encode()).hexdigest()[:32]
