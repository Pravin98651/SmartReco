"""
app/config.py — Centralised settings via Pydantic Settings.
All values are read from environment variables (or .env file).
"""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    app_name: str = "SmartReco"
    debug: bool = False
    frontend_url: str = "http://localhost:8000"

    # Mesh API (mandatory — all LLM calls route here)
    mesh_api_key: str
    mesh_base_url: str = "https://api.meshapi.ai/v1"
    mesh_llm_model: str = "anthropic/claude-sonnet-4-5"
    mesh_embedding_model: str = "openai/text-embedding-3-large"

    # PostgreSQL (Neon)
    database_url: str

    # Qdrant Cloud
    qdrant_url: str
    qdrant_api_key: str
    qdrant_collection: str = "smartreco_products"

    # Auth
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 10080  # 7 days

    # LangSmith (observability bonus)
    langchain_api_key: str = ""
    langchain_tracing_v2: str = "false"
    langchain_project: str = "smartreco"

    # Email / SMTP (daily digest bonus)
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "SmartReco <noreply@smartreco.ai>"

    # Recommendation trigger thresholds
    rec_min_new_events: int = 5
    rec_min_minutes_since_last: int = 10
    rec_stale_hours: int = 1

    # Vector embedding dimension (text-embedding-3-large)
    embedding_dimension: int = 3072


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings singleton — safe to call anywhere."""
    s = Settings()
    import os
    os.environ["LANGCHAIN_API_KEY"] = s.langchain_api_key
    os.environ["LANGCHAIN_TRACING_V2"] = s.langchain_tracing_v2
    os.environ["LANGCHAIN_PROJECT"] = s.langchain_project.strip('"').strip("'")
    return s
