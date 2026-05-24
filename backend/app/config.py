from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # ── On-premises Exchange (EWS) ────────────────────────────────────────
    # Hostname of the Exchange server (e.g. mail.yourcompany.com).
    # exchangelib appends /EWS/Exchange.asmx automatically.
    EWS_SERVER: str
    # Windows NTLM domain (e.g. COMPANY). Leave blank to use UPN-style login.
    EWS_DOMAIN: str = ""
    # Email address domain suffix used to build SMTP addresses (e.g. yourcompany.com).
    EWS_EMAIL_DOMAIN: str
    # Set False only for internal Exchange servers with self-signed certificates.
    EWS_VERIFY_SSL: bool = True

    # ── LLM (OpenAI-compatible local endpoint) ────────────────────────────
    LLM_BASE_URL: str
    LLM_MODEL_NAME: str = "qwen2.5:14b"

    # ── Qdrant ────────────────────────────────────────────────────────────
    QDRANT_HOST: str = "localhost"
    QDRANT_PORT: int = 6333

    # ── App security ──────────────────────────────────────────────────────
    SECRET_KEY: str
    ENVIRONMENT: str = "development"
    # Session token lifetime in seconds (default: 8 hours)
    SESSION_MAX_AGE: int = 28800

    class Config:
        env_file = ".env"


settings = Settings()
