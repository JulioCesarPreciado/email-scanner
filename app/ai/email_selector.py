"""Candidate email selection before sending context to the local model."""

import re
import unicodedata

from app.ai.response_parser import parse_response
from app.config import OLLAMA_EMAIL_LIMIT


STOPWORDS = {
    "a", "al", "algo", "con", "contra", "correo", "correos", "de", "del", "desde",
    "dime", "el", "ella", "ellos", "en", "entre", "es", "ese", "eso", "esta",
    "estas", "este", "estos", "la", "las", "le", "les", "lo", "los", "mail",
    "mails", "me", "mi", "mis", "muestra", "muestrame", "para", "por", "que",
    "quiero", "si", "sí", "solo", "son", "su", "sus", "te", "todos", "un",
    "una", "unas", "unos", "y", "ya",
}
CONFIRM_WORDS = {"si", "sí", "confirma", "confirmo", "adelante", "borralos",
                 "bórralos", "eliminalos", "elimínalos"}


def normalize_text(text):
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower()


def extract_terms(user_input):
    normalized = normalize_text(user_input)
    terms = [t for t in re.findall(r"[a-z0-9_.@-]{3,}", normalized) if t not in STOPWORDS]
    if any(t in normalized for t in ("password", "contrasena", "clave", "credencial", "token", "secret")):
        terms.extend(["password", "contrasena", "clave", "credencial", "token", "secret", "api"])
    return list(dict.fromkeys(terms))


def last_listed_ids(history):
    for turn in reversed(history):
        if turn.get("role") != "assistant":
            continue
        try:
            data = parse_response(turn.get("content", ""))
        except Exception:
            data = None
        if isinstance(data, dict) and data.get("action") in ("list", "delete"):
            ids = data.get("ids") or []
            if ids:
                return [int(i) for i in ids if str(i).isdigit()]
    return []


def select_emails_for_prompt(emails, history, user_input):
    normalized_input = normalize_text(user_input)
    terms = extract_terms(user_input)
    if any(normalize_text(w) in normalized_input.split() for w in CONFIRM_WORDS):
        pending = set(last_listed_ids(history))
        selected = [e for e in emails if e["id"] in pending]
        if selected:
            return selected[:OLLAMA_EMAIL_LIMIT], terms, "confirmacion"
    if terms:
        scored = []
        for e in emails:
            score = 0
            if any(t in normalize_text(e.get("from", "")) for t in terms):
                score += 5
            if any(t in normalize_text(e.get("subject", "")) for t in terms):
                score += 4
            if any(t in normalize_text(e.get("folder", "")) for t in terms):
                score += 2
            if any(t in normalize_text(e.get("to", "")) for t in terms):
                score += 2
            if any(t in normalize_text(e.get("date", "")) for t in terms):
                score += 1
            if score:
                scored.append((score, e))
        if scored:
            scored.sort(key=lambda x: (-x[0], x[1]["id"]))
            return [e for _, e in scored[:OLLAMA_EMAIL_LIMIT]], terms, "filtrado"
    return emails[:OLLAMA_EMAIL_LIMIT], terms, "muestra"
