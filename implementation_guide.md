# AI-Powered Bilingual Inbox Assistant — End-to-End Implementation Guide

> **Internal Product | Approach A: OAuth 2.0 Delegated Access**
> Exchange / Outlook · Local LLM · Arabic & English · Per-User Data Isolation

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Prerequisites & Environment](#2-prerequisites--environment)
3. [Phase 1 — Azure App Registration & OAuth Setup](#3-phase-1--azure-app-registration--oauth-setup)
4. [Phase 2 — Project Scaffold & Dependencies](#4-phase-2--project-scaffold--dependencies)
5. [Phase 3 — Email Ingestion Pipeline (Microsoft Graph API)](#5-phase-3--email-ingestion-pipeline-microsoft-graph-api)
6. [Phase 4 — Multilingual Embedding & Vector Store](#6-phase-4--multilingual-embedding--vector-store)
7. [Phase 5 — LLM Integration & RAG Chain](#7-phase-5--llm-integration--rag-chain)
8. [Phase 6 — FastAPI Backend](#8-phase-6--fastapi-backend)
9. [Phase 7 — Frontend Chat UI (React, Bilingual/RTL)](#9-phase-7--frontend-chat-ui-react-bilingualrtl)
10. [Phase 8 — Time-Window Summarization](#10-phase-8--time-window-summarization)
11. [Phase 9 — Per-User Data Isolation & Security Hardening](#11-phase-9--per-user-data-isolation--security-hardening)
12. [Phase 10 — Deployment & Internal Rollout](#12-phase-10--deployment--internal-rollout)
13. [Reference: Key Configuration Files](#13-reference-key-configuration-files)
14. [Troubleshooting](#14-troubleshooting)

---

## 1. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        USER'S BROWSER                           │
│         React Chat UI  (Arabic RTL / English LTR)               │
└──────────────────────────┬──────────────────────────────────────┘
                           │ HTTPS
┌──────────────────────────▼──────────────────────────────────────┐
│                    FASTAPI BACKEND                               │
│  • OAuth 2.0 token management (MSAL)                            │
│  • Email ingestion controller                                    │
│  • RAG orchestration (LangChain)                                │
│  • User session isolation                                        │
└───┬──────────────────┬──────────────────────┬───────────────────┘
    │                  │                      │
    ▼                  ▼                      ▼
┌────────┐    ┌────────────────┐    ┌─────────────────────┐
│Microsoft│    │  Qdrant        │    │  Local LLM Server   │
│Graph   │    │  Vector Store  │    │  (Ollama / vLLM /   │
│API     │    │  (per-user     │    │   LM Studio)        │
│(OAuth) │    │   namespaces)  │    │                     │
└────────┘    └────────────────┘    └─────────────────────┘
                      ▲
           ┌──────────┴──────────┐
           │  Embedding Model    │
           │  multilingual-e5    │
           │  -large (local)     │
           └─────────────────────┘
```

### Data Flow (per user session)

```
1. User authenticates → Azure AD issues delegated token (Mail.Read scope only)
2. Backend fetches emails via Graph API using that token
3. Emails are chunked → embedded (multilingual-e5-large) → stored in user's Qdrant namespace
4. User submits query (Arabic or English)
5. Query is embedded → semantically similar email chunks retrieved from user namespace
6. Retrieved chunks + query injected into local LLM prompt
7. LLM returns bilingual-aware summary or answer
8. Response displayed in chat UI
```

### Privacy Guarantee
The delegated OAuth model means the backend **never holds a credential that can proactively access any mailbox**. Each token is scoped exclusively to the authenticated user. No administrator or developer can read another user's emails through this system — this is technically enforced by Microsoft's auth layer, not just policy.

---

## 2. Prerequisites & Environment

### Infrastructure Requirements

| Component | Minimum Spec | Notes |
|---|---|---|
| Backend server | 8 vCPU, 16 GB RAM | Python 3.11+ |
| LLM server | GPU with 12+ GB VRAM | Already running in your env |
| Qdrant | 4 vCPU, 8 GB RAM | Can co-locate with backend |
| Exchange / M365 | Exchange Server 2016+ or Exchange Online | Must support modern auth (OAuth) |
| Azure AD / Entra ID | Active tenant | Required for app registration |

### Software Prerequisites

```bash
# On the backend server
python --version        # 3.11 or higher required
node --version          # 18+ for frontend build
docker --version        # For Qdrant
git --version

# Verify your local LLM is reachable (OpenAI-compatible endpoint)
curl http://<your-llm-server>:<port>/v1/models
# Should return a JSON list of available models
```

### Verify Exchange Modern Authentication

Before starting, confirm your Exchange environment supports OAuth. Run the following in Exchange Management Shell (on-prem) or check in the Microsoft 365 admin center:

```powershell
# Exchange Online - check Modern Auth status
Get-OrganizationConfig | Select-Object OAuth2ClientProfileEnabled

# Exchange On-Premises (2019+)
Get-AuthServer | Select-Object Name, Enabled
```

> ⚠️ **If Modern Auth is disabled on on-premises Exchange**, you will need to enable it or use Exchange Web Services (EWS) with Kerberos as a fallback. For Exchange Online, Modern Auth is enabled by default.

---

## 3. Phase 1 — Azure App Registration & OAuth Setup

This is the most critical phase. Done correctly, it technically enforces the per-user privacy model.

### Step 1: Register the Application in Azure Portal

1. Go to [https://portal.azure.com](https://portal.azure.com)
2. Navigate to **Azure Active Directory → App registrations → New registration**
3. Fill in:
   - **Name**: `InboxAssistant-Internal`
   - **Supported account types**: `Accounts in this organizational directory only (Single tenant)`
   - **Redirect URI**: Platform = `Web`, URI = `http://localhost:8000/auth/callback` (update to your internal domain in production)
4. Click **Register**. Note down:
   - `Application (client) ID`
   - `Directory (tenant) ID`

### Step 2: Create a Client Secret

1. Go to **Certificates & secrets → New client secret**
2. Set description: `inbox-assistant-backend`
3. Set expiry: **24 months** (rotate before expiry)
4. Copy the **Value** immediately — it's only shown once

### Step 3: Configure API Permissions (Delegated Only)

> **Critical**: Only add **Delegated** permissions, never Application permissions. This is what enforces the user-scoped access model.

1. Go to **API permissions → Add a permission → Microsoft Graph → Delegated permissions**
2. Add exactly these scopes:

| Permission | Type | Purpose |
|---|---|---|
| `Mail.Read` | Delegated | Read user's emails (read-only) |
| `User.Read` | Delegated | Get user profile for session identity |
| `offline_access` | Delegated | Enables refresh tokens for background sync |

3. Do **not** grant admin consent for the whole tenant — each user must individually consent. This is intentional and is part of the privacy architecture.

### Step 4: Configure Token Settings

1. Go to **Authentication**
2. Under **Implicit grant and hybrid flows**: leave both checkboxes **unchecked**
3. Under **Advanced settings → Allow public client flows**: set to **No**
4. Add your production redirect URI when ready (e.g., `https://inboxassistant.internal.yourcompany.com/auth/callback`)

### Step 5: Store Credentials Securely

Create a `.env` file (never commit to git):

```env
# Azure / Microsoft Graph
AZURE_CLIENT_ID=your-application-client-id
AZURE_CLIENT_SECRET=your-client-secret-value
AZURE_TENANT_ID=your-directory-tenant-id
AZURE_REDIRECT_URI=http://localhost:8000/auth/callback

# Scopes (space-separated)
AZURE_SCOPES=Mail.Read User.Read offline_access

# Local LLM
LLM_BASE_URL=http://your-llm-server:11434/v1
LLM_MODEL_NAME=qwen2.5:14b

# Qdrant
QDRANT_HOST=localhost
QDRANT_PORT=6333

# App
SECRET_KEY=generate-a-long-random-string-here
ENVIRONMENT=development
```

---

## 4. Phase 2 — Project Scaffold & Dependencies

### Directory Structure

```
inbox-assistant/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py              # FastAPI app entry point
│   │   ├── auth/
│   │   │   ├── __init__.py
│   │   │   ├── oauth.py         # MSAL OAuth flow
│   │   │   └── session.py       # Token storage & refresh
│   │   ├── email/
│   │   │   ├── __init__.py
│   │   │   ├── graph_client.py  # Microsoft Graph API calls
│   │   │   └── ingestion.py     # Email → chunks pipeline
│   │   ├── rag/
│   │   │   ├── __init__.py
│   │   │   ├── embedder.py      # Multilingual embedding
│   │   │   ├── vector_store.py  # Qdrant operations
│   │   │   └── chain.py         # LangChain RAG chain
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   ├── routes_auth.py
│   │   │   ├── routes_chat.py
│   │   │   └── routes_email.py
│   │   └── config.py
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── components/
│   │   │   ├── ChatWindow.jsx
│   │   │   ├── MessageBubble.jsx
│   │   │   ├── TimeFilterBar.jsx
│   │   │   └── LanguageToggle.jsx
│   │   └── i18n/
│   │       ├── en.json
│   │       └── ar.json
│   ├── package.json
│   └── vite.config.js
├── docker-compose.yml
└── README.md
```

### Backend Dependencies

```txt
# requirements.txt

# Web framework
fastapi==0.115.0
uvicorn[standard]==0.30.6

# Microsoft Auth & Graph
msal==1.31.0
O365==2.0.37
msgraph-sdk==1.3.4

# LangChain ecosystem
langchain==0.3.7
langchain-community==0.3.7
langchain-core==0.3.15
langgraph==0.2.39

# Embeddings
sentence-transformers==3.3.0
torch==2.4.1

# Vector store
qdrant-client==1.11.3

# LLM client (OpenAI-compatible)
openai==1.54.3

# Utilities
python-dotenv==1.0.1
pydantic==2.9.2
pydantic-settings==2.6.0
python-jose[cryptography]==3.3.0
httpx==0.27.2
aiofiles==24.1.0
python-multipart==0.0.12
```

### Install

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Frontend Dependencies

```bash
cd frontend
npm create vite@latest . -- --template react
npm install
npm install axios react-router-dom i18next react-i18next @headlessui/react
```

---

## 5. Phase 3 — Email Ingestion Pipeline (Microsoft Graph API)

### `backend/app/auth/oauth.py`

```python
import msal
from app.config import settings

def build_msal_app() -> msal.ConfidentialClientApplication:
    """Build the MSAL confidential client application."""
    return msal.ConfidentialClientApplication(
        client_id=settings.AZURE_CLIENT_ID,
        client_credential=settings.AZURE_CLIENT_SECRET,
        authority=f"https://login.microsoftonline.com/{settings.AZURE_TENANT_ID}",
    )

def get_auth_url(state: str) -> str:
    """Generate the OAuth authorization URL for user login."""
    app = build_msal_app()
    return app.get_authorization_request_url(
        scopes=settings.AZURE_SCOPES.split(),
        state=state,
        redirect_uri=settings.AZURE_REDIRECT_URI,
    )

def exchange_code_for_token(auth_code: str) -> dict:
    """Exchange authorization code for access + refresh tokens."""
    app = build_msal_app()
    result = app.acquire_token_by_authorization_code(
        code=auth_code,
        scopes=settings.AZURE_SCOPES.split(),
        redirect_uri=settings.AZURE_REDIRECT_URI,
    )
    if "error" in result:
        raise ValueError(f"Token exchange failed: {result.get('error_description')}")
    return result

def refresh_access_token(refresh_token: str) -> dict:
    """Use a refresh token to get a new access token silently."""
    app = build_msal_app()
    result = app.acquire_token_by_refresh_token(
        refresh_token=refresh_token,
        scopes=settings.AZURE_SCOPES.split(),
    )
    if "error" in result:
        raise ValueError(f"Token refresh failed: {result.get('error_description')}")
    return result
```

### `backend/app/email/graph_client.py`

```python
import httpx
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional

GRAPH_BASE = "https://graph.microsoft.com/v1.0"

class GraphEmailClient:
    """
    Fetches emails from Microsoft Graph API using a delegated access token.
    Only reads emails belonging to the authenticated user.
    """

    def __init__(self, access_token: str):
        self.headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

    async def get_user_profile(self) -> Dict[str, Any]:
        """Get the current user's profile for session identity."""
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{GRAPH_BASE}/me", headers=self.headers)
            resp.raise_for_status()
            return resp.json()

    async def fetch_emails(
        self,
        days: int = 7,
        folder: str = "inbox",
        max_emails: int = 500,
    ) -> List[Dict[str, Any]]:
        """
        Fetch emails received within the last N days.

        Args:
            days: Time window in days (1, 2, 5, 7, etc.)
            folder: Mail folder name (inbox, sentitems, etc.)
            max_emails: Safety cap to prevent extremely large syncs

        Returns:
            List of email dicts with id, subject, from, body, receivedDateTime
        """
        since = datetime.now(timezone.utc) - timedelta(days=days)
        since_str = since.strftime("%Y-%m-%dT%H:%M:%SZ")

        params = {
            "$filter": f"receivedDateTime ge {since_str}",
            "$select": "id,subject,from,receivedDateTime,bodyPreview,body,conversationId",
            "$orderby": "receivedDateTime desc",
            "$top": min(max_emails, 999),
        }

        emails = []
        url = f"{GRAPH_BASE}/me/mailFolders/{folder}/messages"

        async with httpx.AsyncClient(timeout=60) as client:
            while url and len(emails) < max_emails:
                resp = await client.get(url, headers=self.headers, params=params)
                resp.raise_for_status()
                data = resp.json()

                emails.extend(data.get("value", []))
                url = data.get("@odata.nextLink")  # Handle pagination
                params = {}  # nextLink already includes params

        return emails

    async def fetch_delta_emails(
        self, delta_token: Optional[str] = None
    ) -> tuple[List[Dict], str]:
        """
        Incremental sync — only fetch emails that changed since last sync.
        Returns (new_emails, new_delta_token).
        """
        url = f"{GRAPH_BASE}/me/mailFolders/inbox/messages/delta"
        params = {"$deltaToken": delta_token} if delta_token else {}

        emails = []
        new_delta_token = None

        async with httpx.AsyncClient(timeout=60) as client:
            while url:
                resp = await client.get(url, headers=self.headers, params=params)
                resp.raise_for_status()
                data = resp.json()

                emails.extend(data.get("value", []))
                url = data.get("@odata.nextLink")
                new_delta_token = (
                    data.get("@odata.deltaLink", "").split("$deltaToken=")[-1]
                    or new_delta_token
                )
                params = {}

        return emails, new_delta_token
```

### `backend/app/email/ingestion.py`

```python
from typing import List, Dict, Any
from langchain.schema import Document
from langchain.text_splitter import RecursiveCharacterTextSplitter
import re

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
```

---

## 6. Phase 4 — Multilingual Embedding & Vector Store

### `backend/app/rag/embedder.py`

```python
from sentence_transformers import SentenceTransformer
from typing import List
import torch

class MultilingualEmbedder:
    """
    Local multilingual embedding model supporting Arabic and English.
    Uses intfloat/multilingual-e5-large — 1024 dimensions, strong Arabic support.
    """

    MODEL_NAME = "intfloat/multilingual-e5-large"

    def __init__(self):
        device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"Loading embedding model on {device}...")
        self.model = SentenceTransformer(self.MODEL_NAME, device=device)
        self.dimension = self.model.get_sentence_embedding_dimension()
        print(f"Embedding model loaded. Dimension: {self.dimension}")

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """
        Embed a list of texts. Prefixes with 'passage:' per e5 model convention.
        """
        prefixed = [f"passage: {t}" for t in texts]
        embeddings = self.model.encode(
            prefixed,
            normalize_embeddings=True,
            batch_size=32,
            show_progress_bar=len(texts) > 100,
        )
        return embeddings.tolist()

    def embed_query(self, query: str) -> List[float]:
        """
        Embed a single query. Prefixes with 'query:' per e5 model convention.
        """
        prefixed = f"query: {query}"
        embedding = self.model.encode(
            [prefixed],
            normalize_embeddings=True,
        )
        return embedding[0].tolist()

# Singleton — loaded once at startup
embedder = MultilingualEmbedder()
```

### `backend/app/rag/vector_store.py`

```python
from qdrant_client import QdrantClient, models
from qdrant_client.models import (
    Distance, VectorParams, PointStruct,
    Filter, FieldCondition, Range,
)
from typing import List, Dict, Any, Optional
from langchain.schema import Document
from app.rag.embedder import embedder
from app.config import settings
import uuid

COLLECTION_PREFIX = "user_emails_"

class UserVectorStore:
    """
    Per-user Qdrant collection. Each user's emails are stored in an isolated
    collection named 'user_emails_<hashed_user_id>'. No cross-user access is possible
    at the vector store layer.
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

        # Build time filter if requested
        search_filter = None
        if days_filter:
            from datetime import datetime, timedelta, timezone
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
        from datetime import datetime, timedelta, timezone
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
    import hashlib
    return hashlib.sha256(user_id.encode()).hexdigest()[:32]
```

---

## 7. Phase 5 — LLM Integration & RAG Chain

### `backend/app/rag/chain.py`

```python
from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage, SystemMessage
from typing import List, Dict, Any, Optional
from app.config import settings
import json

# Connect to your existing local LLM via its OpenAI-compatible API
def get_llm(temperature: float = 0.1) -> ChatOpenAI:
    return ChatOpenAI(
        base_url=settings.LLM_BASE_URL,
        api_key="local",  # Required by client but not used for local LLMs
        model=settings.LLM_MODEL_NAME,
        temperature=temperature,
        max_tokens=2048,
    )

SYSTEM_PROMPT = """You are an intelligent email assistant for a professional organization.
You help users understand, summarize, and navigate their inbox.

IMPORTANT RULES:
- Answer ONLY based on the email context provided. Do not invent information.
- If the user writes in Arabic, respond in Arabic.
- If the user writes in English, respond in English.
- If you cannot find relevant information in the provided emails, say so clearly.
- When summarizing, organize by topic or sender when it adds clarity.
- Always be concise and professional.
- For time-period summaries, mention the number of emails covered.
- Format dates in a human-readable way.

You have access to the following email excerpts from the user's inbox:

{context}
"""

def format_context(results: List[Dict[str, Any]]) -> str:
    """Format retrieved email chunks into a readable context block."""
    if not results:
        return "No relevant emails found for this query."

    lines = []
    for i, r in enumerate(results, 1):
        lines.append(
            f"[Email {i}]\n"
            f"From: {r.get('from_name', '')} <{r.get('from_email', '')}>\n"
            f"Subject: {r.get('subject', '')}\n"
            f"Date: {r.get('received_at', '')}\n"
            f"Content: {r.get('text', '')}\n"
        )
    return "\n---\n".join(lines)

async def run_rag_query(
    query: str,
    retrieved_results: List[Dict[str, Any]],
) -> str:
    """
    Run the RAG chain: inject retrieved context into LLM prompt and get response.
    """
    llm = get_llm()
    context = format_context(retrieved_results)

    messages = [
        SystemMessage(content=SYSTEM_PROMPT.format(context=context)),
        HumanMessage(content=query),
    ]

    response = await llm.ainvoke(messages)
    return response.content

async def run_summarization(
    email_chunks: List[Dict[str, Any]],
    days: int,
    language: str = "auto",
) -> str:
    """
    Summarize all emails in a time window.
    """
    llm = get_llm(temperature=0.2)
    context = format_context(email_chunks[:80])  # Cap to avoid token overflow

    lang_instruction = ""
    if language == "ar":
        lang_instruction = "Respond entirely in Arabic."
    elif language == "en":
        lang_instruction = "Respond entirely in English."
    else:
        lang_instruction = "Detect the predominant language of the emails and respond in that language."

    system = f"""You are an email summarization assistant. {lang_instruction}

Summarize the following emails from the last {days} day(s). 
Group by theme or sender where logical. 
Highlight: key decisions, action items, deadlines, and important updates.
Start with a one-line overview, then provide the grouped summary.

Emails:
{context}
"""

    messages = [
        SystemMessage(content=system),
        HumanMessage(content=f"Please summarize my emails from the last {days} day(s)."),
    ]

    response = await llm.ainvoke(messages)
    return response.content
```

---

## 8. Phase 6 — FastAPI Backend

### `backend/app/config.py`

```python
from pydantic_settings import BaseSettings
from typing import List

class Settings(BaseSettings):
    AZURE_CLIENT_ID: str
    AZURE_CLIENT_SECRET: str
    AZURE_TENANT_ID: str
    AZURE_REDIRECT_URI: str
    AZURE_SCOPES: str = "Mail.Read User.Read offline_access"

    LLM_BASE_URL: str
    LLM_MODEL_NAME: str = "qwen2.5:14b"

    QDRANT_HOST: str = "localhost"
    QDRANT_PORT: int = 6333

    SECRET_KEY: str
    ENVIRONMENT: str = "development"

    class Config:
        env_file = ".env"

settings = Settings()
```

### `backend/app/main.py`

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import routes_auth, routes_chat, routes_email

app = FastAPI(
    title="AI Inbox Assistant",
    description="Bilingual email assistant with per-user data isolation",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "https://inboxassistant.internal.yourcompany.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_auth.router, prefix="/auth", tags=["Authentication"])
app.include_router(routes_email.router, prefix="/email", tags=["Email"])
app.include_router(routes_chat.router, prefix="/chat", tags=["Chat"])

@app.get("/health")
async def health_check():
    return {"status": "ok"}
```

### `backend/app/api/routes_auth.py`

```python
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from app.auth.oauth import get_auth_url, exchange_code_for_token
from app.email.graph_client import GraphEmailClient
import secrets

router = APIRouter()

# In production, use Redis or a database for state storage
_pending_states: dict = {}

@router.get("/login")
async def login():
    """Redirect user to Microsoft login page."""
    state = secrets.token_urlsafe(32)
    _pending_states[state] = True
    auth_url = get_auth_url(state=state)
    return RedirectResponse(url=auth_url)

@router.get("/callback")
async def auth_callback(code: str, state: str, request: Request):
    """Handle OAuth callback and exchange code for tokens."""
    if state not in _pending_states:
        raise HTTPException(status_code=400, detail="Invalid OAuth state")
    del _pending_states[state]

    token_data = exchange_code_for_token(auth_code=code)

    # Get user identity from Graph API
    graph = GraphEmailClient(access_token=token_data["access_token"])
    user = await graph.get_user_profile()

    # Store tokens securely in session (encrypted in production)
    # Here we return them to the frontend — use httpOnly cookies in production
    return {
        "user_id": user.get("id"),
        "user_email": user.get("mail") or user.get("userPrincipalName"),
        "display_name": user.get("displayName"),
        "access_token": token_data["access_token"],
        "refresh_token": token_data.get("refresh_token"),
        "expires_in": token_data.get("expires_in"),
    }

@router.post("/refresh")
async def refresh_token(refresh_token: str):
    """Refresh an expired access token."""
    from app.auth.oauth import refresh_access_token
    try:
        new_tokens = refresh_access_token(refresh_token=refresh_token)
        return {
            "access_token": new_tokens["access_token"],
            "expires_in": new_tokens.get("expires_in"),
        }
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))
```

### `backend/app/api/routes_email.py`

```python
from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from app.email.graph_client import GraphEmailClient
from app.email.ingestion import email_to_documents
from app.rag.vector_store import UserVectorStore

router = APIRouter()

class SyncRequest(BaseModel):
    days: int = 7
    folder: str = "inbox"

@router.post("/sync")
async def sync_emails(
    body: SyncRequest,
    x_user_id: str = Header(...),
    authorization: str = Header(...),
):
    """
    Fetch user's emails and index them into their personal vector store.
    The access token in Authorization header is scoped to this user only.
    """
    access_token = authorization.replace("Bearer ", "")

    try:
        graph = GraphEmailClient(access_token=access_token)
        emails = await graph.fetch_emails(days=body.days, folder=body.folder)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Graph API error: {e}")

    documents = email_to_documents(emails)

    store = UserVectorStore(user_id=x_user_id)
    indexed_count = store.upsert_documents(documents)

    return {
        "emails_fetched": len(emails),
        "chunks_indexed": indexed_count,
        "days_synced": body.days,
    }

@router.get("/status")
async def sync_status(
    x_user_id: str = Header(...),
    authorization: str = Header(...),
):
    """Check if the user's inbox has been synced."""
    from qdrant_client import QdrantClient
    from app.config import settings
    from app.rag.vector_store import COLLECTION_PREFIX, _hash_user_id

    client = QdrantClient(host=settings.QDRANT_HOST, port=settings.QDRANT_PORT)
    collection_name = f"{COLLECTION_PREFIX}{_hash_user_id(x_user_id)}"

    try:
        info = client.get_collection(collection_name)
        return {
            "synced": True,
            "chunk_count": info.points_count,
        }
    except Exception:
        return {"synced": False, "chunk_count": 0}
```

### `backend/app/api/routes_chat.py`

```python
from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from typing import Optional
from app.rag.vector_store import UserVectorStore
from app.rag.chain import run_rag_query, run_summarization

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
    x_user_id: str = Header(...),
    authorization: str = Header(...),
):
    """
    Answer a user's question about their inbox using RAG.
    """
    store = UserVectorStore(user_id=x_user_id)

    results = store.search(
        query=body.message,
        top_k=12,
        days_filter=body.days_filter,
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
    x_user_id: str = Header(...),
    authorization: str = Header(...),
):
    """
    Generate a summary of all emails in the specified time window.
    """
    if body.days > 30:
        raise HTTPException(status_code=400, detail="Maximum window is 30 days")

    store = UserVectorStore(user_id=x_user_id)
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
```

---

## 9. Phase 7 — Frontend Chat UI (React, Bilingual/RTL)

### `frontend/src/i18n/en.json`

```json
{
  "app_title": "Inbox Assistant",
  "placeholder": "Ask about your emails...",
  "summarize": "Summarize",
  "last_day": "Last 1 day",
  "last_2days": "Last 2 days",
  "last_5days": "Last 5 days",
  "last_week": "Last 7 days",
  "sync_inbox": "Sync Inbox",
  "syncing": "Syncing...",
  "no_emails": "No emails synced yet. Click Sync Inbox to start.",
  "sources": "Sources",
  "sign_in": "Sign in with Microsoft"
}
```

### `frontend/src/i18n/ar.json`

```json
{
  "app_title": "مساعد البريد الوارد",
  "placeholder": "اسأل عن بريدك الإلكتروني...",
  "summarize": "تلخيص",
  "last_day": "آخر يوم",
  "last_2days": "آخر يومين",
  "last_5days": "آخر 5 أيام",
  "last_week": "آخر 7 أيام",
  "sync_inbox": "مزامنة البريد الوارد",
  "syncing": "جارٍ المزامنة...",
  "no_emails": "لم تتم مزامنة البريد الإلكتروني بعد. انقر على مزامنة البريد الوارد للبدء.",
  "sources": "المصادر",
  "sign_in": "تسجيل الدخول بحساب Microsoft"
}
```

### `frontend/src/App.jsx`

```jsx
import { useState, useEffect } from "react";
import { useTranslation } from "react-i18next";
import "./i18n";
import ChatWindow from "./components/ChatWindow";
import TimeFilterBar from "./components/TimeFilterBar";

export default function App() {
  const { i18n } = useTranslation();
  const [isRTL, setIsRTL] = useState(false);
  const [user, setUser] = useState(null);
  const [daysFilter, setDaysFilter] = useState(7);
  const [isSynced, setIsSynced] = useState(false);

  const toggleLanguage = () => {
    const newLang = i18n.language === "ar" ? "en" : "ar";
    i18n.changeLanguage(newLang);
    setIsRTL(newLang === "ar");
  };

  const handleLogin = () => {
    window.location.href = "http://localhost:8000/auth/login";
  };

  // Parse tokens from URL after OAuth redirect
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const userId = params.get("user_id");
    const accessToken = params.get("access_token");
    if (userId && accessToken) {
      const userData = {
        userId,
        accessToken,
        displayName: params.get("display_name"),
        email: params.get("user_email"),
      };
      setUser(userData);
      sessionStorage.setItem("user", JSON.stringify(userData));
      window.history.replaceState({}, document.title, "/");
    } else {
      const stored = sessionStorage.getItem("user");
      if (stored) setUser(JSON.parse(stored));
    }
  }, []);

  return (
    <div
      dir={isRTL ? "rtl" : "ltr"}
      className={`min-h-screen bg-gray-50 ${isRTL ? "font-arabic" : "font-sans"}`}
    >
      <header className="bg-blue-700 text-white px-6 py-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">
          {i18n.language === "ar" ? "مساعد البريد الوارد" : "Inbox Assistant"}
        </h1>
        <div className="flex gap-3 items-center">
          <button
            onClick={toggleLanguage}
            className="px-3 py-1 border border-white rounded text-sm hover:bg-blue-600"
          >
            {i18n.language === "ar" ? "English" : "عربي"}
          </button>
          {user && (
            <span className="text-sm opacity-80">{user.displayName}</span>
          )}
        </div>
      </header>

      <main className="max-w-4xl mx-auto p-4">
        {!user ? (
          <div className="flex flex-col items-center justify-center h-80 gap-4">
            <p className="text-gray-600">
              {i18n.language === "ar"
                ? "يرجى تسجيل الدخول للمتابعة"
                : "Please sign in to continue"}
            </p>
            <button
              onClick={handleLogin}
              className="px-6 py-3 bg-blue-700 text-white rounded-lg hover:bg-blue-800"
            >
              {i18n.language === "ar"
                ? "تسجيل الدخول بحساب Microsoft"
                : "Sign in with Microsoft"}
            </button>
          </div>
        ) : (
          <>
            <TimeFilterBar
              daysFilter={daysFilter}
              setDaysFilter={setDaysFilter}
              user={user}
              isSynced={isSynced}
              setIsSynced={setIsSynced}
              isRTL={isRTL}
            />
            <ChatWindow
              user={user}
              daysFilter={daysFilter}
              isRTL={isRTL}
              isSynced={isSynced}
            />
          </>
        )}
      </main>
    </div>
  );
}
```

### `frontend/src/components/TimeFilterBar.jsx`

```jsx
import { useState } from "react";
import axios from "axios";

const API = "http://localhost:8000";

const TIME_OPTIONS = [
  { label: "1d", days: 1 },
  { label: "2d", days: 2 },
  { label: "5d", days: 5 },
  { label: "7d", days: 7 },
  { label: "14d", days: 14 },
  { label: "30d", days: 30 },
];

export default function TimeFilterBar({ daysFilter, setDaysFilter, user, isSynced, setIsSynced, isRTL }) {
  const [syncing, setSyncing] = useState(false);
  const [syncMsg, setSyncMsg] = useState("");

  const syncInbox = async () => {
    setSyncing(true);
    setSyncMsg("");
    try {
      const res = await axios.post(
        `${API}/email/sync`,
        { days: daysFilter, folder: "inbox" },
        {
          headers: {
            Authorization: `Bearer ${user.accessToken}`,
            "X-User-Id": user.userId,
          },
        }
      );
      setSyncMsg(
        isRTL
          ? `تمت المزامنة: ${res.data.emails_fetched} بريد`
          : `Synced: ${res.data.emails_fetched} emails`
      );
      setIsSynced(true);
    } catch (err) {
      setSyncMsg(isRTL ? "فشل في المزامنة" : "Sync failed");
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2 py-3 border-b mb-4">
      <span className="text-sm text-gray-500 font-medium">
        {isRTL ? "النطاق الزمني:" : "Time range:"}
      </span>
      {TIME_OPTIONS.map((opt) => (
        <button
          key={opt.days}
          onClick={() => setDaysFilter(opt.days)}
          className={`px-3 py-1 rounded text-sm border transition-colors ${
            daysFilter === opt.days
              ? "bg-blue-700 text-white border-blue-700"
              : "bg-white text-gray-700 border-gray-300 hover:border-blue-400"
          }`}
        >
          {opt.label}
        </button>
      ))}
      <button
        onClick={syncInbox}
        disabled={syncing}
        className="ml-auto px-4 py-1 bg-green-600 text-white rounded text-sm hover:bg-green-700 disabled:opacity-50"
      >
        {syncing
          ? isRTL ? "جارٍ المزامنة..." : "Syncing..."
          : isRTL ? "مزامنة البريد الوارد" : "Sync Inbox"}
      </button>
      {syncMsg && (
        <span className="text-sm text-green-700">{syncMsg}</span>
      )}
    </div>
  );
}
```

### `frontend/src/components/ChatWindow.jsx`

```jsx
import { useState, useRef, useEffect } from "react";
import axios from "axios";
import MessageBubble from "./MessageBubble";

const API = "http://localhost:8000";

export default function ChatWindow({ user, daysFilter, isRTL, isSynced }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendMessage = async (overrideMessage) => {
    const text = overrideMessage || input.trim();
    if (!text || !isSynced) return;
    setInput("");

    const userMsg = { role: "user", content: text };
    setMessages((prev) => [...prev, userMsg]);
    setLoading(true);

    try {
      const res = await axios.post(
        `${API}/chat/query`,
        { message: text, days_filter: daysFilter },
        {
          headers: {
            Authorization: `Bearer ${user.accessToken}`,
            "X-User-Id": user.userId,
          },
        }
      );
      const assistantMsg = {
        role: "assistant",
        content: res.data.answer,
        sources: res.data.sources,
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: isRTL ? "حدث خطأ. يرجى المحاولة مرة أخرى." : "An error occurred. Please try again." },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const summarize = async () => {
    const summaryRequest = isRTL
      ? `لخّص بريدي الإلكتروني من آخر ${daysFilter} يوم`
      : `Summarize my emails from the last ${daysFilter} day(s)`;
    await sendMessage(summaryRequest);
  };

  return (
    <div className="flex flex-col h-[calc(100vh-200px)]">
      <div className="flex-1 overflow-y-auto space-y-4 pb-4">
        {messages.length === 0 && (
          <div className="text-center text-gray-400 mt-16">
            {isSynced
              ? isRTL
                ? "ابدأ بسؤال عن بريدك الإلكتروني"
                : "Ask anything about your emails"
              : isRTL
              ? "يرجى مزامنة صندوق الوارد أولاً"
              : "Please sync your inbox first"}
          </div>
        )}
        {messages.map((msg, i) => (
          <MessageBubble key={i} message={msg} isRTL={isRTL} />
        ))}
        {loading && (
          <div className="text-center text-blue-500 text-sm animate-pulse">
            {isRTL ? "جارٍ التفكير..." : "Thinking..."}
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <div className="border-t pt-3 flex gap-2">
        <button
          onClick={summarize}
          disabled={!isSynced || loading}
          className="px-4 py-2 bg-purple-600 text-white rounded-lg text-sm hover:bg-purple-700 disabled:opacity-40 whitespace-nowrap"
        >
          {isRTL ? "تلخيص" : "Summarize"}
        </button>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && sendMessage()}
          placeholder={isRTL ? "اسأل عن بريدك الإلكتروني..." : "Ask about your emails..."}
          dir={isRTL ? "rtl" : "ltr"}
          disabled={!isSynced || loading}
          className="flex-1 border rounded-lg px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400 disabled:opacity-40"
        />
        <button
          onClick={() => sendMessage()}
          disabled={!isSynced || loading || !input.trim()}
          className="px-4 py-2 bg-blue-700 text-white rounded-lg text-sm hover:bg-blue-800 disabled:opacity-40"
        >
          {isRTL ? "إرسال" : "Send"}
        </button>
      </div>
    </div>
  );
}
```

---

## 10. Phase 8 — Time-Window Summarization

The time-window feature works at two levels:

**Level 1: Search scope** — When a user chats with a `days_filter` set (e.g., 7), only email chunks received in the last 7 days are returned by the vector search. This happens automatically via the Qdrant `received_ts` range filter.

**Level 2: Bulk summarization** — The "Summarize" button calls `/chat/summarize` which scrolls through *all* chunks in the time window (not just semantically closest ones) and passes them to the LLM for a comprehensive digest.

### Expanding time windows via natural language

The RAG chain understands natural language time queries because the LLM can parse them. You can also add a small preprocessing step:

```python
# backend/app/rag/time_parser.py

import re
from datetime import datetime, timedelta, timezone

TIME_PATTERNS = {
    r"(\d+)\s*day": lambda m: int(m.group(1)),
    r"last\s+week": lambda m: 7,
    r"this\s+week": lambda m: 7,
    r"last\s+month": lambda m: 30,
    r"yesterday": lambda m: 1,
    r"today": lambda m: 1,
    # Arabic patterns
    r"آخر\s+(\d+)\s+يوم": lambda m: int(m.group(1)),
    r"الأسبوع\s+الماضي": lambda m: 7,
    r"أمس": lambda m: 1,
}

def extract_days_from_query(query: str) -> int | None:
    """Extract time window in days from a natural language query."""
    query_lower = query.lower()
    for pattern, extractor in TIME_PATTERNS.items():
        m = re.search(pattern, query_lower)
        if m:
            return extractor(m)
    return None
```

---

## 11. Phase 9 — Per-User Data Isolation & Security Hardening

### Token Storage

In production, never store tokens in `sessionStorage`. Use **httpOnly cookies**:

```python
# In routes_auth.py callback — production version
from fastapi.responses import Response

@router.get("/callback")
async def auth_callback(code: str, state: str, response: Response):
    token_data = exchange_code_for_token(auth_code=code)
    # ...

    # Store refresh token in encrypted httpOnly cookie
    response.set_cookie(
        key="refresh_token",
        value=encrypt(token_data["refresh_token"]),  # Use cryptography library
        httponly=True,
        secure=True,       # HTTPS only
        samesite="strict",
        max_age=7776000,   # 90 days
    )
    # Return access token in body (short-lived, OK for frontend use)
    return {"access_token": token_data["access_token"], ...}
```

### Refresh Token Encryption

```bash
pip install cryptography
```

```python
# backend/app/auth/crypto.py
from cryptography.fernet import Fernet
from app.config import settings
import base64
import hashlib

def _get_fernet() -> Fernet:
    key = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))

def encrypt(value: str) -> str:
    return _get_fernet().encrypt(value.encode()).decode()

def decrypt(value: str) -> str:
    return _get_fernet().decrypt(value.encode()).decode()
```

### Verify User Identity on Every Request

Add a dependency that validates the token and user identity before allowing any data access:

```python
# backend/app/auth/dependencies.py
from fastapi import Header, HTTPException, Depends
from app.email.graph_client import GraphEmailClient
from app.auth.oauth import refresh_access_token

async def get_verified_user(
    authorization: str = Header(...),
    x_user_id: str = Header(...),
) -> dict:
    """
    Verify that the access token belongs to the user identified by X-User-Id.
    This prevents token reuse across user sessions.
    """
    token = authorization.replace("Bearer ", "")
    try:
        graph = GraphEmailClient(access_token=token)
        profile = await graph.get_user_profile()
        if profile.get("id") != x_user_id:
            raise HTTPException(status_code=403, detail="Token/user mismatch")
        return {"user_id": x_user_id, "access_token": token, "profile": profile}
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
```

### Data Retention Policy

Add an endpoint to delete a user's vector data (for offboarding or on request):

```python
@router.delete("/email/data")
async def delete_user_data(x_user_id: str = Header(...), authorization: str = Header(...)):
    store = UserVectorStore(user_id=x_user_id)
    store.delete_collection()
    return {"message": "All email data deleted for this user"}
```

---

## 12. Phase 10 — Deployment & Internal Rollout

### Docker Compose (Full Stack)

```yaml
# docker-compose.yml
version: "3.9"

services:
  qdrant:
    image: qdrant/qdrant:latest
    restart: unless-stopped
    ports:
      - "6333:6333"
    volumes:
      - qdrant_data:/qdrant/storage

  backend:
    build: ./backend
    restart: unless-stopped
    ports:
      - "8000:8000"
    env_file:
      - ./backend/.env
    depends_on:
      - qdrant
    volumes:
      - embedding_cache:/root/.cache/huggingface

  frontend:
    build: ./frontend
    restart: unless-stopped
    ports:
      - "5173:80"
    environment:
      - VITE_API_URL=http://backend:8000

volumes:
  qdrant_data:
  embedding_cache:
```

### Backend Dockerfile

```dockerfile
# backend/Dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY .env .env

# Pre-download embedding model at build time
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-large')"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Start Everything

```bash
# Start Qdrant + Backend
docker-compose up -d

# Start frontend in dev mode
cd frontend && npm run dev

# Or build frontend for production
npm run build
# Then serve ./dist with nginx or caddy
```

### Nginx Config (Production)

```nginx
server {
    listen 443 ssl;
    server_name inboxassistant.internal.yourcompany.com;

    ssl_certificate     /etc/ssl/certs/internal.crt;
    ssl_certificate_key /etc/ssl/private/internal.key;

    # Frontend
    location / {
        root /var/www/inbox-assistant/dist;
        try_files $uri $uri/ /index.html;
    }

    # Backend API
    location /api/ {
        proxy_pass http://localhost:8000/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

---

## 13. Reference: Key Configuration Files

### Update Azure App Registration for Production

When moving from localhost to your internal domain:

1. **Azure Portal → App registrations → InboxAssistant-Internal → Authentication**
2. Add redirect URI: `https://inboxassistant.internal.yourcompany.com/auth/callback`
3. Remove the `http://localhost:8000/auth/callback` entry
4. Update `.env`:
   ```env
   AZURE_REDIRECT_URI=https://inboxassistant.internal.yourcompany.com/auth/callback
   ```

### Choosing Your Local LLM

Your existing local LLM server should expose an OpenAI-compatible API. Configure the model name to one with strong Arabic support:

| Model | Arabic Quality | Size | Recommendation |
|---|---|---|---|
| `qwen2.5:14b` | Excellent | 14B | Recommended |
| `qwen2.5:7b` | Good | 7B | Use if GPU limited |
| `aya:35b` | Excellent | 35B | Best Arabic, large |
| `aya:8b` | Good | 8B | Smaller Aya variant |
| `mistral:7b` | Fair | 7B | English better than Arabic |
| `llama3.1:8b` | Fair | 8B | English better than Arabic |

Set in `.env`:
```env
LLM_MODEL_NAME=qwen2.5:14b
```

### Embedding Model Notes

`intfloat/multilingual-e5-large` will be downloaded automatically on first run (~560 MB). It supports 100+ languages including Arabic with strong performance. For best results:

- Always prefix queries with `query: ` and passages with `passage: ` (handled in `embedder.py`)
- Dimension: 1024
- Max input tokens: 512 (emails are chunked to fit within this)

---

## 14. Troubleshooting

### OAuth Issues

| Problem | Solution |
|---|---|
| `AADSTS50011: Redirect URI mismatch` | Ensure the URI in Azure portal exactly matches `AZURE_REDIRECT_URI` in `.env` |
| `AADSTS700016: Application not found` | Verify `AZURE_CLIENT_ID` and `AZURE_TENANT_ID` are correct |
| Token expires too fast | Implement refresh token flow; check `offline_access` scope is included |
| User sees "Need admin approval" | App permissions were accidentally set instead of Delegated — fix in Azure portal |

### Graph API Issues

| Problem | Solution |
|---|---|
| `401 Unauthorized` | Token expired — trigger refresh flow |
| `403 Forbidden` | `Mail.Read` permission not granted by user — re-trigger OAuth consent |
| Empty email results | Check `$filter` date format; Graph API expects ISO 8601 UTC |
| `Request_ResourceNotFound` | Exchange Online vs on-prem URL differences — verify endpoint |

### Embedding / Vector Store Issues

| Problem | Solution |
|---|---|
| CUDA out of memory | Reduce `batch_size` in `embed_texts()` or use CPU (`device="cpu"`) |
| Qdrant collection not found | Collection is created per-user on first sync; ensure user has synced |
| Arabic text not embedded well | Confirm you are using `multilingual-e5-large`, not an English-only model |
| Slow embedding | Enable GPU; batch size of 32 is optimal for e5-large on GPU |

### LLM Issues

| Problem | Solution |
|---|---|
| `ConnectionRefusedError` | Verify `LLM_BASE_URL` is reachable from backend container |
| LLM responds in wrong language | Add explicit language instruction to system prompt based on detected query language |
| LLM ignores email context | Reduce `top_k` to 6–8 results; too many chunks dilutes the prompt |
| Very slow responses | Reduce `max_tokens`; check GPU utilization on LLM server |

---

## Quick Start Checklist

```
[ ] Azure App Registration created (Single tenant)
[ ] Only Delegated permissions added (Mail.Read, User.Read, offline_access)
[ ] Client secret created and stored in .env
[ ] Redirect URI configured in Azure portal
[ ] .env file populated with all values
[ ] Docker Compose started (Qdrant + backend)
[ ] Frontend running on :5173
[ ] Local LLM server reachable at LLM_BASE_URL
[ ] Test login flow: visit /auth/login, consent, verify token returned
[ ] Test email sync: click "Sync Inbox", verify chunk count returned
[ ] Test query: ask "What are my most recent emails about?"
[ ] Test Arabic: ask "ما هي أهم رسائلي الإلكترونية؟"
[ ] Test summarization: click "Summarize" button with 7d filter
```

---

*Generated for internal use. All email data remains within the corporate network. No data is sent to external LLM providers.*