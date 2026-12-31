from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    data_dir: Path = BACKEND_DIR / "data"
    datasets_dir: Path = REPO_DIR / "datasets"
    database_url: str = ""  # empty -> SQLite inside data_dir
    cors_origins: str = "http://localhost:3000"

    # Auth. Without a Supabase project only the guest demo is available.
    supabase_url: str = ""
    supabase_jwt_secret: str = ""  # only for projects still on legacy HS256 signing
    demo_secret: str = ""  # empty -> generated once and stored in data_dir

    # Providers are tried in this order; those without credentials are skipped.
    llm_providers: str = "gemini,groq,openrouter,ollama"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-lite-latest"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    openrouter_api_key: str = ""
    openrouter_model: str = "openrouter/free"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b-instruct"
    ollama_enabled: bool = True
    # Longest silence allowed before trying the next provider. Local models need far longer.
    llm_timeout_seconds: float = 25
    ollama_timeout_seconds: float = 180

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    rerank_enabled: bool = True

    max_upload_mb: int = 5
    guest_daily_calls: int = 60
    user_daily_calls: int = 200
    guest_ttl_hours: int = 24
    demo_sessions_per_ip_hour: int = 10

    @property
    def db_url(self) -> str:
        url = self.database_url or f"sqlite:///{self.data_dir / 'careerpilot.db'}"
        # Supabase hands out postgres:// or postgresql:// URLs; SQLAlchemy needs the driver.
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    return settings
