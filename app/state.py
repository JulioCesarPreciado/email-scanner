"""Shared in-memory state for the current local server process."""

import threading


state = {
    "imap": None,
    "emails": [],
    "history": [],
    "connected": False,
    "password": None,
    "sync": {"status": "idle", "folder": "", "total": 0, "done": 0},
}

state_lock = threading.Lock()
