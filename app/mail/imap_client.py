"""IMAP connection helpers."""

import imaplib

from app.config import EMAIL_USER, IMAP_HOST, IMAP_PORT
from app.state import state, state_lock


def open_imap():
    """Open a fresh IMAP connection using the password saved for this process."""
    with state_lock:
        pwd = state.get("password")
    if not pwd:
        raise RuntimeError("No hay contraseña guardada en estado")
    imap = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
    imap.login(EMAIL_USER, pwd)
    return imap
