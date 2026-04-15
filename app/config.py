"""Application configuration loaded from the project `.env` file."""

from pathlib import Path
import os
import sys


BASE_DIR = Path(__file__).resolve().parent.parent
UI_DIR = BASE_DIR / "ui"
ENV_PATH = BASE_DIR / ".env"
DB_PATH = BASE_DIR / "cache.db"
DEFAULT_PORT = 8765


def load_env(path=ENV_PATH):
    if not path.exists():
        print(f"❌ No se encontró .env en: {path}")
        sys.exit(1)

    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


load_env()

IMAP_HOST = os.environ.get("IMAP_HOST")
IMAP_PORT = int(os.environ.get("IMAP_PORT", 993))
EMAIL_USER = os.environ.get("EMAIL_USER")
EMAIL_PASS = os.environ.get("EMAIL_PASSWORD")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
OLLAMA_NUM_CTX = int(os.environ.get("OLLAMA_NUM_CTX", "8192"))
OLLAMA_EMAIL_LIMIT = int(os.environ.get("OLLAMA_EMAIL_LIMIT", "120"))
