#!/usr/bin/env python3
"""Compatibility entrypoint for the Email Scanner backend."""

import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.server import main


if __name__ == "__main__":
    main()
