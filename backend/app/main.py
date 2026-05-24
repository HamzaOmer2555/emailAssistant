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
