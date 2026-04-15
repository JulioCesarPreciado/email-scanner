"""HTTP request handlers for the local web UI and API."""

import imaplib
import json
import mimetypes
import threading
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

from app.ai.email_selector import select_emails_for_prompt
from app.ai.ollama_client import call_ollama
from app.ai.prompts import build_prompt
from app.ai.response_parser import parse_response
from app.config import EMAIL_PASS, EMAIL_USER, IMAP_HOST, IMAP_PORT, UI_DIR
from app.mail.attachments import get_attachment_data, get_attachments_zip
from app.mail.deletion import delete_emails_by_ids
from app.mail.folders import load_emails_cached
from app.mail.messages import get_full_email
from app.state import state, state_lock
from app.storage.database import db_get_all_emails


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", len(body))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, filename):
        content = (UI_DIR / filename).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", len(content))
        self.end_headers()
        self.wfile.write(content)

    def read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length)) if length else {}

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path, params = parsed.path, parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            self.send_html("index.html")
        elif path == "/email":
            self.send_html("email.html")
        elif path.startswith("/static/"):
            self.send_static(path)
        elif path == "/api/status":
            with state_lock:
                self.send_json({"connected": state["connected"],
                                "email": EMAIL_USER, "count": len(state["emails"])})
        elif path == "/api/sync_progress":
            with state_lock:
                self.send_json(state["sync"])
        elif path == "/api/emails":
            with state_lock:
                self.send_json({"emails": state["emails"]})
        elif path == "/api/email":
            self.handle_email(params)
        elif path == "/api/attachment":
            self.handle_attachment(params)
        elif path == "/api/attachments.zip":
            self.handle_attachments_zip(params)
        else:
            self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        body = self.read_body()

        if self.path == "/api/connect":
            self.handle_connect(body)
        elif self.path == "/api/chat":
            self.handle_chat(body)
        elif self.path == "/api/delete":
            self.handle_delete(body)
        else:
            self.send_json({"error": "Not found"}, 404)

    def find_email_meta(self, email_id):
        with state_lock:
            if not state["connected"]:
                return None, {"error": "No conectado"}, 400
            meta = next((e for e in state["emails"] if e["id"] == email_id), None)
            if not meta:
                return None, {"error": "No encontrado"}, 404
            return meta, None, None

    def send_static(self, request_path):
        static_root = (UI_DIR / "static").resolve()
        relative = request_path.removeprefix("/static/").lstrip("/")
        target = (static_root / relative).resolve()
        try:
            target.relative_to(static_root)
        except ValueError:
            return self.send_json({"error": "Not found"}, 404)
        if not target.is_file():
            return self.send_json({"error": "Not found"}, 404)

        content = target.read_bytes()
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", len(content))
        self.end_headers()
        self.wfile.write(content)

    def handle_email(self, params):
        email_id = int(params.get("id", ["-1"])[0])
        meta, error, status = self.find_email_meta(email_id)
        if error:
            return self.send_json(error, status)
        try:
            self.send_json(get_full_email(meta))
        except Exception as e:
            self.send_json({"error": str(e)}, 500)

    def handle_attachment(self, params):
        email_id = int(params.get("id", ["-1"])[0])
        attach_index = int(params.get("index", ["0"])[0])
        meta, error, status = self.find_email_meta(email_id)
        if error:
            return self.send_json(error, status)
        try:
            att = get_attachment_data(meta, attach_index)
            if not att:
                return self.send_json({"error": "Adjunto no encontrado"}, 404)
            safe = att["name"].encode("ascii", "replace").decode()
            self.send_response(200)
            self.send_header("Content-Type", att["content_type"])
            self.send_header("Content-Disposition", f'attachment; filename="{safe}"')
            self.send_header("Content-Length", len(att["data"]))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(att["data"])
        except Exception as e:
            self.send_json({"error": str(e)}, 500)

    def handle_attachments_zip(self, params):
        email_id = int(params.get("id", ["-1"])[0])
        meta, error, status = self.find_email_meta(email_id)
        if error:
            return self.send_json(error, status)
        try:
            bundle = get_attachments_zip(meta)
            if not bundle:
                return self.send_json({"error": "Este correo no tiene adjuntos"}, 404)
            safe = bundle["name"].encode("ascii", "replace").decode()
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", f'attachment; filename="{safe}"')
            self.send_header("Content-Length", len(bundle["data"]))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(bundle["data"])
        except Exception as e:
            self.send_json({"error": str(e)}, 500)

    def handle_connect(self, body):
        password = body.get("password") or EMAIL_PASS
        if not password:
            return self.send_json({"error": "Se requiere contraseña"}, 400)
        try:
            imap = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
            imap.login(EMAIL_USER, password)
            print("✅ Login OK")

            cached = db_get_all_emails()
            if cached:
                print(f"   ⚡ {len(cached)} correos desde caché")
                with state_lock:
                    state["imap"] = imap
                    state["emails"] = cached
                    state["connected"] = True
                    state["history"] = []
                    state["password"] = password
                    state["sync"] = {"status": "syncing", "folder": "", "total": 0, "done": 0}
                folder_counts = count_by_folder(cached)
                self.send_json({"ok": True, "count": len(cached),
                                "folders": folder_counts, "from_cache": True})
                threading.Thread(target=sync_in_background, args=(imap,), daemon=True).start()
            else:
                print("   🆕 Primera vez — sync completo...")
                with state_lock:
                    state["sync"] = {"status": "syncing", "folder": "", "total": 0, "done": 0}
                emails, _ = load_emails_cached(imap, update_sync_progress)
                with state_lock:
                    state["imap"] = imap
                    state["emails"] = emails
                    state["connected"] = True
                    state["history"] = []
                    state["password"] = password
                    state["sync"] = {"status": "done", "folder": "",
                                     "total": len(emails), "done": len(emails)}
                self.send_json({"ok": True, "count": len(emails),
                                "folders": count_by_folder(emails), "from_cache": False})
        except Exception as e:
            print(f"❌ {e}")
            self.send_json({"error": str(e)}, 401)

    def handle_chat(self, body):
        msg = body.get("message", "")
        if not msg:
            return self.send_json({"error": "Mensaje vacío"}, 400)
        with state_lock:
            if not state["connected"]:
                return self.send_json({"error": "No conectado"}, 400)
            emails = state["emails"]
            history = state["history"]
        prompt_emails, terms, mode = select_emails_for_prompt(emails, history, msg)
        print(f"🤖 {len(prompt_emails)}/{len(emails)} correos → Ollama (modo={mode})")

        if mode == "confirmacion" and prompt_emails:
            ids = [e["id"] for e in prompt_emails]
            count = len(ids)
            data = {"action": "delete", "ids": ids,
                    "reason": f"El usuario confirmó eliminar {count} correo{'s' if count != 1 else ''}."}
            raw = json.dumps(data)
            print("   ↩️  Confirmación directa — saltando Ollama")
        else:
            prompt = build_prompt(prompt_emails, history, msg, len(emails), mode, terms)
            raw = call_ollama(prompt)
            data = parse_response(raw) or {"action": "answer",
                                           "message": "Sin respuesta del modelo. Intenta con un filtro más específico."}

        with state_lock:
            state["history"].append({"role": "user", "content": msg})
            state["history"].append({"role": "assistant", "content": raw or ""})
            state["history"] = state["history"][-10:]
        self.send_json(data)

    def handle_delete(self, body):
        ids = body.get("ids", [])
        with state_lock:
            if not state["connected"]:
                return self.send_json({"error": "No conectado"}, 400)
            emails = state["emails"]
        deleted = delete_emails_by_ids(emails, ids)
        with state_lock:
            state["emails"] = [e for e in state["emails"] if e["id"] not in deleted]
        self.send_json({"deleted": len(deleted), "remaining": len(state["emails"])})


def count_by_folder(emails):
    folder_counts = {}
    for email_meta in emails:
        folder = email_meta["folder"]
        folder_counts[folder] = folder_counts.get(folder, 0) + 1
    return folder_counts


def update_sync_progress(folder, i, total):
    with state_lock:
        state["sync"] = {"status": "syncing", "folder": folder, "total": total, "done": i}


def sync_in_background(imap):
    try:
        emails, _ = load_emails_cached(imap, update_sync_progress)
        with state_lock:
            state["emails"] = emails
            state["sync"] = {"status": "done", "folder": "",
                             "total": len(emails), "done": len(emails)}
        print(f"✅ Sync completo: {len(emails)} correos")
    except Exception as e:
        print(f"⚠️  Error en sync background: {e}")
        with state_lock:
            state["sync"]["status"] = "error"
