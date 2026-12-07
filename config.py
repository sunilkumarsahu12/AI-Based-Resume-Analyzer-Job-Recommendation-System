"""Environment-based configuration for the Flask application."""

import os
import secrets
from datetime import timedelta
from pathlib import Path

from database.db import DEFAULT_DATABASE_PATH
from models.train_model import DEFAULT_ARTIFACT_PATH

PROJECT_ROOT = Path(__file__).resolve().parent


def load_config() -> dict[str, object]:
    """Return local-development defaults and production-safe cookie settings."""
    is_production = os.environ.get("APP_ENV", "development").strip().lower() == "production"
    secret_key = os.environ.get("SECRET_KEY")
    if is_production and not secret_key:
        raise RuntimeError("SECRET_KEY must be configured when APP_ENV=production.")
    if not secret_key:
        secret_key = secrets.token_hex(32)

    return {
        "SECRET_KEY": secret_key,
        "ENVIRONMENT": "production" if is_production else "development",
        "DEBUG": not is_production,
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": is_production,
        "PERMANENT_SESSION_LIFETIME": timedelta(minutes=30),
        "MAX_CONTENT_LENGTH": 5 * 1024 * 1024 + 64 * 1024,
        "DATABASE_PATH": Path(os.environ.get("DATABASE_PATH", str(DEFAULT_DATABASE_PATH))),
        "MODEL_ARTIFACT_PATH": Path(
            os.environ.get("MODEL_ARTIFACT_PATH", str(DEFAULT_ARTIFACT_PATH))
        ),
        "OLLAMA_BASE_URL": os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
        "OLLAMA_MODEL": os.environ.get("OLLAMA_MODEL", "llama3.2:3b"),
    }
