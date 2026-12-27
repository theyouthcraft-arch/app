"""Runtime configuration (12-factor: everything overridable via environment / backend/.env)."""

from __future__ import annotations

import base64
import os
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_prefix="YC_", extra="ignore")

    env: str = "development"
    data_dir: Path = BACKEND_DIR / "data"
    database_url: str = ""  # default: sqlite file in data_dir (set postgresql+psycopg://... for Postgres)

    # Secrets. If unset, a random key is generated once and persisted under data_dir (dev only).
    jwt_secret: str = ""
    storage_encryption_key: str = ""  # base64-encoded 32-byte AES-256-GCM key

    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 30
    cookie_secure: bool = False
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    google_client_id: str = ""  # enables "Sign in with Google" when set

    # Zero-data-retention multimodal LLM fallback (optional; requires user consent).
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    max_upload_mb: int = 20
    consent_version: str = "2026-12-v1"

    # Scoring engine: "auto" (Lean binary if built, else Python reference), "lean", or "python".
    scoring_engine: str = "auto"
    lean_core_bin: Path = REPO_DIR / "core-lean" / ".lake" / "build" / "bin" / "youthcraft-core"

    # Background worker: run inside the API process (default) or separately via `python -m app.worker`.
    run_worker_in_process: bool = True
    worker_poll_seconds: float = 1.0

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            url = self.database_url.strip()
            if url.startswith("postgres://"):
                return "postgresql+psycopg://" + url[len("postgres://") :]
            if url.startswith("postgresql://"):
                return "postgresql+psycopg://" + url[len("postgresql://") :]
            return url
        return f"sqlite:///{self.data_dir / 'youthcraft.db'}"

    @property
    def blob_dir(self) -> Path:
        return self.data_dir / "blobs"

    def _persisted_secret(self, name: str, factory) -> str:
        path = self.data_dir / name
        if path.exists():
            return path.read_text().strip()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        value = factory()
        path.write_text(value)
        os.chmod(path, 0o600)
        return value

    @property
    def jwt_key(self) -> str:
        return self.jwt_secret or self._persisted_secret("jwt.secret", lambda: secrets.token_urlsafe(48))

    @property
    def storage_key_bytes(self) -> bytes:
        raw = self.storage_encryption_key or self._persisted_secret(
            "storage.key", lambda: base64.b64encode(secrets.token_bytes(32)).decode()
        )
        key = base64.b64decode(raw)
        if len(key) != 32:
            raise ValueError("YC_STORAGE_ENCRYPTION_KEY must be base64 of exactly 32 bytes")
        return key

    @property
    def llm_available(self) -> bool:
        return bool(self.gemini_api_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s
