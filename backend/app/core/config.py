"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Runtime settings for the WardWise backend."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "WardWise API"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False

    # Gemini AI (kept strictly on backend)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    # Optional Firebase settings
    FIREBASE_PROJECT_ID: str = ""
    FIREBASE_STORAGE_BUCKET: str = ""
    GOOGLE_APPLICATION_CREDENTIALS: str = ""

    # Persistence & local file storage
    STORAGE_BACKEND: str = "sqlite"
    DATABASE_PATH: str = str(BACKEND_DIR / "data" / "wardwise.db")
    UPLOAD_DIR: str = str(BACKEND_DIR / "data" / "uploads")

    # Upload limits (20 MB default per notice/image integration spec)
    MAX_PDF_SIZE_MB: int = 20
    MAX_IMAGE_SIZE_MB: int = 20

    # Demo-only admin token (NOT a verified government credential)
    DEMO_ADMIN_TOKEN: str = "wardwise-demo-admin-token"

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origins_list(self) -> List[str]:
        """Return configured CORS origins as a cleaned list."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def max_pdf_bytes(self) -> int:
        return self.MAX_PDF_SIZE_MB * 1024 * 1024

    @property
    def max_image_bytes(self) -> int:
        return self.MAX_IMAGE_SIZE_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
