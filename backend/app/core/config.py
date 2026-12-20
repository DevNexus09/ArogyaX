from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repo root. In the Docker image this path has no .env, which is fine:
# Railway (and docker-compose) pass real environment variables, and those always win over the file.
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    # App
    app_env: str = "development"
    api_base_url: str = "http://localhost:8000"
    frontend_origin: str = "http://localhost:5173"  # comma list; the first one is used in emails
    git_sha: str = Field(
        default="dev", validation_alias=AliasChoices("GIT_SHA", "RAILWAY_GIT_COMMIT_SHA")
    )

    # Database
    database_url: str
    database_url_direct: str = ""

    # Auth
    jwt_secret: SecretStr
    jwt_access_ttl_min: int = 15
    refresh_ttl_days: int = 30

    # Object storage
    s3_endpoint: str = "http://localhost:9000"
    s3_bucket: str = "arogyax-dev"
    s3_access_key: SecretStr = SecretStr("")
    s3_secret_key: SecretStr = SecretStr("")

    # Email
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    mail_from: str = "ArogyaX <no-reply@arogyax.local>"

    # Web push
    vapid_public_key: str = ""
    vapid_private_key: SecretStr = SecretStr("")
    vapid_subject: str = ""

    # LLM
    llm_answer_routes: str = ""
    llm_gemini_api_key: SecretStr = SecretStr("")
    llm_openrouter_api_key: SecretStr = SecretStr("")
    llm_ollama_base_url: str = ""
    llm_ollama_token: SecretStr = SecretStr("")

    # Voice
    groq_api_key: SecretStr = SecretStr("")

    # Telemedicine
    cf_turn_key_id: str = ""
    cf_turn_api_token: SecretStr = SecretStr("")

    # Models & content packs
    hf_token: SecretStr = SecretStr("")
    hf_models_repo: str = ""

    # Jobs
    jobs_secret: SecretStr

    # Prescriptions
    prescription_signing_key_path: str = ""

    # Observability
    sentry_dsn: SecretStr = SecretStr("")

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.frontend_origin.split(",") if o.strip()]

    @property
    def frontend_url(self) -> str:
        """Base URL for links in emails."""
        return self.cors_origins[0]

    @property
    def migration_database_url(self) -> str:
        """Alembic must not go through the Neon pooler: prefer the direct URL when set."""
        return self.database_url_direct or self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()  # required fields (DATABASE_URL, JWT_SECRET, JOBS_SECRET) come from the env
