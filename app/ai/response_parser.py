"""Parsing helpers for model responses."""

import json


def parse_response(text):
    if not text:
        return None
    clean = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        return json.loads(clean)
    except Exception:
        start, end = clean.find("{"), clean.rfind("}") + 1
        if start != -1 and end > start:
            try:
                return json.loads(clean[start:end])
            except Exception:
                pass
    return {"action": "answer", "message": text}
