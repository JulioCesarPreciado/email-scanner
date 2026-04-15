#!/usr/bin/env python3
"""Entrypoint for the local Email Scanner backend."""

import sys
from http.server import HTTPServer
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import DB_PATH, DEFAULT_PORT, EMAIL_USER, OLLAMA_MODEL
from app.state import state
from app.storage.database import init_db
from app.web.handlers import Handler


def main():
    init_db()
    port = DEFAULT_PORT
    print(f"✉️  Email Agent  —  {EMAIL_USER}")
    print(f"   IA: {OLLAMA_MODEL} · Caché: {DB_PATH}")
    print(f"   Abre http://localhost:{port}\n")
    server = HTTPServer(("localhost", port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Servidor detenido.")
        if state.get("imap"):
            try:
                state["imap"].logout()
            except Exception:
                pass


if __name__ == "__main__":
    main()
