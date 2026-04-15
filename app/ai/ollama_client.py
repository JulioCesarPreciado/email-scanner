"""Ollama API client."""

import json
import urllib.error
import urllib.request

from app.config import OLLAMA_MODEL, OLLAMA_NUM_CTX, OLLAMA_URL


def call_ollama(prompt):
    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": "Responde solo con JSON válido, sin markdown ni texto adicional."},
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "format": "json",
        "think": False,
        "options": {"temperature": 0, "num_ctx": OLLAMA_NUM_CTX},
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{OLLAMA_URL.rstrip('/')}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as response:
            data = json.loads(response.read().decode("utf-8"))
            msg = data.get("message") or {}
            return (msg.get("content") or data.get("response") or "").strip()
    except urllib.error.URLError as e:
        print(f"Ollama no disponible: {e}")
        return None
    except Exception as e:
        print(f"Ollama error: {e}")
        return None
