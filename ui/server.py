#!/usr/bin/env python3
"""
server.py — Backend HTTP para el agente de correo con IA
Corre en http://localhost:8765
"""

import imaplib
import email
import sqlite3
import getpass
import os, sys, json, threading, re, unicodedata, urllib.request, urllib.error, io, zipfile
from datetime import datetime, timezone
from email.header import decode_header
from email import policy
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs

# ─── Cargar .env ──────────────────────────────────────────────────────────────
def load_env():
    path = Path(__file__).parent.parent / ".env"
    if not path.exists():
        print(f"❌ No se encontró .env en: {path}"); sys.exit(1)
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line: continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())

load_env()
IMAP_HOST      = os.environ.get("IMAP_HOST")
IMAP_PORT      = int(os.environ.get("IMAP_PORT", 993))
EMAIL_USER     = os.environ.get("EMAIL_USER")
EMAIL_PASS     = os.environ.get("EMAIL_PASSWORD")
OLLAMA_URL     = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL   = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
OLLAMA_NUM_CTX = int(os.environ.get("OLLAMA_NUM_CTX", "8192"))
OLLAMA_EMAIL_LIMIT = int(os.environ.get("OLLAMA_EMAIL_LIMIT", "120"))
DB_PATH = Path(__file__).parent.parent / "cache.db"

# ─── Estado global ────────────────────────────────────────────────────────────
state = {"imap": None, "emails": [], "history": [], "connected": False,
         "password": None,   # guardada para abrir conexiones secundarias
         "sync": {"status": "idle", "folder": "", "total": 0, "done": 0}}
state_lock = threading.Lock()

def open_imap():
    """Abre una conexión IMAP fresca usando las credenciales guardadas."""
    with state_lock:
        pwd = state.get("password")
    if not pwd:
        raise RuntimeError("No hay contraseña guardada en estado")
    imap = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
    imap.login(EMAIL_USER, pwd)
    return imap

STOPWORDS = {
    "a","al","algo","con","contra","correo","correos","de","del","desde",
    "dime","el","ella","ellos","en","entre","es","ese","eso","esta",
    "estas","este","estos","la","las","le","les","lo","los","mail",
    "mails","me","mi","mis","muestra","muestrame","para","por","que",
    "quiero","si","sí","solo","son","su","sus","te","todos","un",
    "una","unas","unos","y","ya",
}
CONFIRM_WORDS = {"si","sí","confirma","confirmo","adelante","borralos",
                 "bórralos","eliminalos","elimínalos"}

# ─── SQLite cache ──────────────────────────────────────────────────────────────
def db_connect():
    con = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db_connect() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS emails (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                uid         TEXT    NOT NULL,
                folder      TEXT    NOT NULL,
                from_addr   TEXT    DEFAULT '',
                to_addr     TEXT    DEFAULT '',
                subject     TEXT    DEFAULT '',
                date        TEXT    DEFAULT '',
                UNIQUE(uid, folder)
            );
            CREATE INDEX IF NOT EXISTS idx_folder ON emails(folder);
            CREATE TABLE IF NOT EXISTS sync_meta (
                folder      TEXT PRIMARY KEY,
                uidvalidity TEXT NOT NULL,
                synced_at   TEXT NOT NULL
            );
        """)

def db_get_all_emails():
    with db_connect() as con:
        rows = con.execute(
            "SELECT id,uid,folder,from_addr,to_addr,subject,date FROM emails ORDER BY id"
        ).fetchall()
    return [{"id": r["id"], "uid": r["uid"], "folder": r["folder"],
             "from": r["from_addr"], "to": r["to_addr"],
             "subject": r["subject"], "date": r["date"]} for r in rows]

def db_get_folder_uids(folder):
    with db_connect() as con:
        rows = con.execute("SELECT uid FROM emails WHERE folder=?", (folder,)).fetchall()
    return {r["uid"] for r in rows}

def db_get_uidvalidity(folder):
    with db_connect() as con:
        row = con.execute("SELECT uidvalidity FROM sync_meta WHERE folder=?", (folder,)).fetchone()
    return row["uidvalidity"] if row else None

def db_set_uidvalidity(folder, uidvalidity):
    with db_connect() as con:
        con.execute("""INSERT INTO sync_meta(folder,uidvalidity,synced_at)
                       VALUES(?,?,?) ON CONFLICT(folder)
                       DO UPDATE SET uidvalidity=excluded.uidvalidity,
                                     synced_at=excluded.synced_at""",
                    (folder, uidvalidity, datetime.now(timezone.utc).isoformat()))

def db_upsert_emails(rows):
    """rows: list of (uid, folder, from_addr, to_addr, subject, date)"""
    with db_connect() as con:
        con.executemany("""
            INSERT OR IGNORE INTO emails(uid,folder,from_addr,to_addr,subject,date)
            VALUES(?,?,?,?,?,?)""", rows)

def db_delete_by_uids(folder, uids):
    if not uids: return
    placeholders = ",".join("?" * len(uids))
    with db_connect() as con:
        con.execute(f"DELETE FROM emails WHERE folder=? AND uid IN ({placeholders})",
                    [folder] + list(uids))

def db_delete_by_ids(ids):
    if not ids: return
    placeholders = ",".join("?" * len(ids))
    with db_connect() as con:
        con.execute(f"DELETE FROM emails WHERE id IN ({placeholders})", ids)

# ─── Helpers IMAP ─────────────────────────────────────────────────────────────
def decode_str(value):
    if not value: return ""
    parts = decode_header(value)
    result = []
    for part, enc in parts:
        if isinstance(part, bytes):
            result.append(part.decode(enc or "utf-8", errors="replace"))
        else:
            result.append(str(part))
    return "".join(result)

def discover_folders(imap):
    _, folder_list = imap.list()
    folders = []
    for item in folder_list:
        if not item: continue
        decoded = item.decode("utf-8", errors="replace")
        match = re.search(r'"[^"]*"\s+"?([^"]+)"?\s*$', decoded)
        if not match:
            match = re.search(r'"[^"]*"\s+(\S+)\s*$', decoded)
        if match:
            name = match.group(1).strip().strip('"')
            if name and name != "NIL":
                folders.append(name)
    if "INBOX" in folders:
        folders.remove("INBOX")
        folders.insert(0, "INBOX")
    return folders

def get_uidvalidity(imap, folder):
    folder_name = f'"{folder}"' if " " in folder else folder
    status, data = imap.select(folder_name, readonly=True)
    if status != "OK": return None, 0
    for item in data:
        if isinstance(item, bytes) and item.startswith(b"[UIDVALIDITY"):
            try: return item.split()[0].decode().strip("[]").split("UIDVALIDITY")[1], 0
            except: pass
    _, resp = imap.response("UIDVALIDITY")
    uv = resp[0].decode() if resp and resp[0] else "0"
    # get total count
    _, cnt = imap.search(None, "ALL")
    total = len(cnt[0].split()) if cnt and cnt[0] else 0
    return uv, total

def sync_folder(imap, folder, progress_cb=None):
    """
    Sincroniza una carpeta con caché SQLite.
    - Si UIDVALIDITY cambió → borra caché de esa carpeta y re-sincroniza completo.
    - Si es igual → solo trae UIDs nuevos (batch) y elimina los borrados.
    Retorna cantidad de correos nuevos agregados.
    """
    folder_name = f'"{folder}"'
    status, _ = imap.select(folder_name, readonly=True)
    if status != "OK":
        # La carpeta ya no existe en el servidor → limpiar del caché
        stale = db_get_folder_uids(folder)
        if stale:
            print(f"   🗑️  {folder}: ya no existe, eliminando {len(stale)} correos del caché")
            db_delete_by_uids(folder, stale)
            with db_connect() as con:
                con.execute("DELETE FROM sync_meta WHERE folder=?", (folder,))
        return 0

    # UIDVALIDITY del servidor
    _, resp = imap.response("UIDVALIDITY")
    server_uv = resp[0].decode().strip() if resp and resp[0] else "0"

    # UIDs en el servidor
    _, data = imap.uid("SEARCH", None, "ALL")
    server_uids = set(data[0].decode().split()) if data and data[0].strip() else set()

    # Comparar UIDVALIDITY
    cached_uv = db_get_uidvalidity(folder)
    if cached_uv != server_uv:
        print(f"   🔄 {folder}: UIDVALIDITY cambió ({cached_uv}→{server_uv}), resync completo")
        db_delete_by_uids(folder, db_get_folder_uids(folder))
        cached_uids = set()
    else:
        cached_uids = db_get_folder_uids(folder)

    # Eliminar del caché los UIDs que ya no existen en el servidor
    deleted_uids = cached_uids - server_uids
    if deleted_uids:
        print(f"   🗑️  {folder}: {len(deleted_uids)} correos eliminados del caché")
        db_delete_by_uids(folder, deleted_uids)

    # Nuevos UIDs a descargar
    new_uids = list(server_uids - cached_uids)
    if not new_uids:
        db_set_uidvalidity(folder, server_uv)
        return 0

    print(f"   📥 {folder}: {len(new_uids)} correos nuevos a descargar (de {len(server_uids)} total)")

    # Batch fetch — una sola llamada IMAP para todos los UIDs nuevos
    BATCH = 200
    rows = []
    for i in range(0, len(new_uids), BATCH):
        chunk = new_uids[i:i+BATCH]
        uid_str = ",".join(chunk)
        try:
            _, msg_data = imap.uid("FETCH", uid_str,
                                   "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE TO)])")
        except Exception as e:
            print(f"   ⚠️  Error fetch batch {folder}: {e}"); continue

        uid_iter = iter(chunk)
        for item in msg_data:
            if not isinstance(item, tuple): continue
            try:
                msg  = email.message_from_bytes(item[1])
                # extraer uid del response envelope
                meta = item[0].decode() if isinstance(item[0], bytes) else str(item[0])
                m = re.search(r"UID\s+(\d+)", meta, re.I)
                uid  = m.group(1) if m else next(uid_iter, "0")
                rows.append((
                    uid, folder,
                    decode_str(msg.get("From", "")),
                    decode_str(msg.get("To", "")),
                    decode_str(msg.get("Subject", "(sin asunto)")),
                    msg.get("Date", ""),
                ))
            except Exception: pass

        if progress_cb:
            progress_cb(min(i + BATCH, len(new_uids)), len(new_uids))

    db_upsert_emails(rows)
    db_set_uidvalidity(folder, server_uv)
    return len(rows)

def load_emails_cached(imap, progress_cb=None):
    folders = discover_folders(imap)
    print(f"   Carpetas: {folders}")
    server_folder_set = set(folders)

    # Purgar carpetas del caché que ya no existen en el servidor
    with db_connect() as con:
        cached_folders = {r[0] for r in con.execute("SELECT DISTINCT folder FROM emails").fetchall()}
    stale_folders = cached_folders - server_folder_set
    for sf in stale_folders:
        stale_uids = db_get_folder_uids(sf)
        if stale_uids:
            print(f"   🗑️  {sf}: carpeta eliminada del servidor, borrando {len(stale_uids)} correos del caché")
            db_delete_by_uids(sf, stale_uids)
            with db_connect() as con:
                con.execute("DELETE FROM sync_meta WHERE folder=?", (sf,))

    total_new = 0
    for i, folder in enumerate(folders):
        if progress_cb:
            progress_cb(folder, i, len(folders))
        try:
            added = sync_folder(imap, folder)
            total_new += added
        except Exception as e:
            print(f"   ⚠️  {folder}: {e}")
    emails = db_get_all_emails()
    print(f"   ✅ {len(emails)} correos en caché ({total_new} nuevos esta sesión)")
    return emails, folders

def fetch_raw_msg(email_meta):
    """Abre una conexión IMAP propia para leer el correo completo.
    Así no interfiere con el hilo de sync que puede estar cambiando carpetas."""
    imap = open_imap()
    try:
        folder = email_meta["folder"]
        # Siempre poner comillas — algunos servidores las requieren incluso sin espacios
        folder_name = f'"{folder}"'
        status, _ = imap.select(folder_name, readonly=True)
        if status != "OK":
            # Intentar sin comillas como fallback
            status, _ = imap.select(folder, readonly=True)
        if status != "OK":
            raise RuntimeError(f"No se pudo seleccionar la carpeta: {folder} (status={status})")
        _, msg_data = imap.uid("FETCH", email_meta["uid"].encode(), "(RFC822)")
        if not msg_data or not isinstance(msg_data[0], tuple):
            raise RuntimeError(f"El correo UID {email_meta['uid']} no existe en {folder}")
        return email.message_from_bytes(msg_data[0][1], policy=policy.default)
    finally:
        try: imap.logout()
        except: pass

def get_full_email(email_meta):
    msg = fetch_raw_msg(email_meta)
    html_body = text_body = None
    attachments = []
    part_index = 0
    if msg.is_multipart():
        for part in msg.walk():
            ct  = part.get_content_type()
            cd  = str(part.get("Content-Disposition", ""))
            name = decode_str(part.get_filename() or "")
            if "attachment" in cd or name:
                payload = part.get_payload(decode=True) or b""
                attachments.append({"index": part_index, "name": name or f"adjunto_{part_index}",
                                     "content_type": ct, "size": len(payload)})
                part_index += 1; continue
            if ct == "text/html" and not html_body:
                cs = part.get_content_charset() or "utf-8"
                try: html_body = part.get_payload(decode=True).decode(cs, errors="replace")
                except: pass
            elif ct == "text/plain" and not text_body:
                cs = part.get_content_charset() or "utf-8"
                try: text_body = part.get_payload(decode=True).decode(cs, errors="replace")
                except: pass
    else:
        ct = msg.get_content_type()
        cs = msg.get_content_charset() or "utf-8"
        try:
            body = msg.get_payload(decode=True).decode(cs, errors="replace")
            if ct == "text/html": html_body = body
            else: text_body = body
        except: pass
    return {"id": email_meta["id"],
            "from": decode_str(msg.get("From", email_meta["from"])),
            "to": decode_str(msg.get("To", email_meta.get("to", ""))),
            "cc": decode_str(msg.get("Cc", "")),
            "subject": decode_str(msg.get("Subject", email_meta["subject"])),
            "date": msg.get("Date", email_meta["date"]),
            "folder": email_meta["folder"],
            "html_body": html_body, "text_body": text_body, "attachments": attachments}

def get_attachment_data(email_meta, attach_index):
    msg = fetch_raw_msg(email_meta)
    idx = 0
    for part in msg.walk():
        cd = str(part.get("Content-Disposition", ""))
        name = part.get_filename()
        if "attachment" in cd or name:
            if idx == attach_index:
                return {"data": part.get_payload(decode=True) or b"",
                        "name": decode_str(name or f"adjunto_{idx}"),
                        "content_type": part.get_content_type()}
            idx += 1
    return None

def safe_zip_name(name, fallback):
    name = decode_str(name or fallback)
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().strip(".")
    return name or fallback

def get_attachments_zip(email_meta):
    msg = fetch_raw_msg(email_meta)
    buffer = io.BytesIO()
    used_names = {}
    count = 0

    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for part in msg.walk():
            cd = str(part.get("Content-Disposition", ""))
            name = part.get_filename()
            if "attachment" not in cd and not name:
                continue

            data = part.get_payload(decode=True) or b""
            base_name = safe_zip_name(name, f"adjunto_{count + 1}")
            stem, ext = os.path.splitext(base_name)
            seen = used_names.get(base_name, 0)
            used_names[base_name] = seen + 1
            zip_name = base_name if seen == 0 else f"{stem}_{seen + 1}{ext}"

            zf.writestr(zip_name, data)
            count += 1

    if count == 0:
        return None

    buffer.seek(0)
    subject = safe_zip_name(email_meta.get("subject", ""), f"correo_{email_meta['id']}")
    return {
        "data": buffer.getvalue(),
        "name": f"{subject}_adjuntos.zip",
        "count": count,
    }

def delete_emails_by_ids(emails, ids_to_delete):
    """Abre su propia conexión IMAP para eliminar — evita Broken pipe
    por reusar la conexión de sync que puede haber expirado."""
    to_del = [e for e in emails if e["id"] in ids_to_delete]
    if not to_del:
        return []
    deleted = []
    imap = open_imap()
    try:
        current_folder = None
        for item in to_del:
            try:
                folder = item["folder"]
                folder_name = f'"{folder}"'
                # Solo hacer SELECT si cambiamos de carpeta
                if folder != current_folder:
                    status, _ = imap.select(folder_name)
                    if status != "OK":
                        status, _ = imap.select(folder)
                    if status != "OK":
                        print(f"  ⚠️  No se pudo seleccionar {folder}")
                        continue
                    current_folder = folder
                imap.uid("STORE", item["uid"].encode(), "+FLAGS", "\\Deleted")
                deleted.append(item["id"])
            except Exception as e:
                print(f"Error eliminando '{item['subject']}': {e}")
        if deleted:
            # Expunge por carpeta
            imap.expunge()
            db_delete_by_ids(deleted)
    finally:
        try: imap.logout()
        except: pass
    return deleted

# ─── Normalización y selección para Ollama ────────────────────────────────────
def normalize_text(text):
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower()

def extract_terms(user_input):
    normalized = normalize_text(user_input)
    terms = [t for t in re.findall(r"[a-z0-9_.@-]{3,}", normalized) if t not in STOPWORDS]
    if any(t in normalized for t in ("password","contrasena","clave","credencial","token","secret")):
        terms.extend(["password","contrasena","clave","credencial","token","secret","api"])
    return list(dict.fromkeys(terms))

def last_listed_ids(history):
    for turn in reversed(history):
        if turn.get("role") != "assistant": continue
        try:
            data = parse_response(turn.get("content",""))
        except: data = None
        if isinstance(data, dict) and data.get("action") in ("list","delete"):
            ids = data.get("ids") or []
            if ids: return [int(i) for i in ids if str(i).isdigit()]
    return []

def select_emails_for_prompt(emails, history, user_input):
    normalized_input = normalize_text(user_input)
    terms = extract_terms(user_input)
    if any(normalize_text(w) in normalized_input.split() for w in CONFIRM_WORDS):
        pending = set(last_listed_ids(history))
        selected = [e for e in emails if e["id"] in pending]
        if selected: return selected[:OLLAMA_EMAIL_LIMIT], terms, "confirmacion"
    if terms:
        scored = []
        for e in emails:
            score = 0
            if any(t in normalize_text(e.get("from","")) for t in terms): score += 5
            if any(t in normalize_text(e.get("subject","")) for t in terms): score += 4
            if any(t in normalize_text(e.get("folder","")) for t in terms): score += 2
            if any(t in normalize_text(e.get("to","")) for t in terms): score += 2
            if any(t in normalize_text(e.get("date","")) for t in terms): score += 1
            if score: scored.append((score, e))
        if scored:
            scored.sort(key=lambda x: (-x[0], x[1]["id"]))
            return [e for _, e in scored[:OLLAMA_EMAIL_LIMIT]], terms, "filtrado"
    return emails[:OLLAMA_EMAIL_LIMIT], terms, "muestra"

# ─── Ollama ───────────────────────────────────────────────────────────────────
def call_ollama(prompt):
    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": "Responde solo con JSON válido, sin markdown ni texto adicional."},
            {"role": "user",   "content": prompt},
        ],
        "stream": False, "format": "json", "think": False,
        "options": {"temperature": 0, "num_ctx": OLLAMA_NUM_CTX},
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{OLLAMA_URL.rstrip('/')}/api/chat", data=payload,
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            data = json.loads(r.read().decode("utf-8"))
            msg = data.get("message") or {}
            return (msg.get("content") or data.get("response") or "").strip()
    except urllib.error.URLError as e:
        print(f"Ollama no disponible: {e}"); return None
    except Exception as e:
        print(f"Ollama error: {e}"); return None

def parse_response(text):
    if not text: return None
    clean = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try: return json.loads(clean)
    except:
        s, e = clean.find("{"), clean.rfind("}") + 1
        if s != -1 and e > s:
            try: return json.loads(clean[s:e])
            except: pass
    return {"action": "answer", "message": text}

def build_prompt(emails, history, user_input, total_emails, mode, terms):
    email_list = "\n".join(
        f'[{e["id"]}] De: {e["from"]} | Asunto: {e["subject"]} | Fecha: {e["date"]} | Carpeta: {e["folder"]}'
        for e in emails)
    history_text = ("\nHISTORIAL:\n" + "\n".join(
        f'{t["role"].upper()}: {t["content"][:1200]}' for t in history[-6:])
        ) if history else ""
    return f"""Eres un agente de correo. La cuenta tiene {total_emails} correos.
Se muestran {len(emails)} candidatos. Modo: {mode}. Términos: {", ".join(terms) or "ninguno"}.

CORREOS CANDIDATOS:
{email_list}
{history_text}

INSTRUCCIÓN: {user_input}

Responde ÚNICAMENTE con JSON válido:
- Mostrar: {{"action":"list","ids":[...],"summary":"texto"}}
- Eliminar (solo si confirmó): {{"action":"delete","ids":[...],"reason":"texto"}}
- Responder: {{"action":"answer","message":"texto"}}
Solo usa IDs de la lista. Si el usuario pide eliminar, primero lista. Responde en español."""

# ─── HTTP Handler ─────────────────────────────────────────────────────────────
class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args): pass

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", len(body))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, filename):
        content = (Path(__file__).parent / filename).read_bytes()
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

        if path in ("/", "/index.html"): self.send_html("index.html")
        elif path == "/email": self.send_html("email.html")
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
            email_id = int(params.get("id",["-1"])[0])
            with state_lock:
                if not state["connected"]: return self.send_json({"error":"No conectado"},400)
                meta = next((e for e in state["emails"] if e["id"]==email_id), None)
                if not meta: return self.send_json({"error":"No encontrado"},404)
            try: self.send_json(get_full_email(meta))
            except Exception as e: self.send_json({"error":str(e)},500)
        elif path == "/api/attachment":
            email_id     = int(params.get("id",  ["-1"])[0])
            attach_index = int(params.get("index",["0"])[0])
            with state_lock:
                if not state["connected"]: return self.send_json({"error":"No conectado"},400)
                meta = next((e for e in state["emails"] if e["id"]==email_id), None)
                if not meta: return self.send_json({"error":"No encontrado"},404)
            try:
                att = get_attachment_data(meta, attach_index)
                if not att: return self.send_json({"error":"Adjunto no encontrado"},404)
                safe = att["name"].encode("ascii","replace").decode()
                self.send_response(200)
                self.send_header("Content-Type", att["content_type"])
                self.send_header("Content-Disposition", f'attachment; filename="{safe}"')
                self.send_header("Content-Length", len(att["data"]))
                self.send_header("Access-Control-Allow-Origin","*")
                self.end_headers()
                self.wfile.write(att["data"])
            except Exception as e: self.send_json({"error":str(e)},500)
        elif path == "/api/attachments.zip":
            email_id = int(params.get("id", ["-1"])[0])
            with state_lock:
                if not state["connected"]: return self.send_json({"error":"No conectado"},400)
                meta = next((e for e in state["emails"] if e["id"]==email_id), None)
                if not meta: return self.send_json({"error":"No encontrado"},404)
            try:
                bundle = get_attachments_zip(meta)
                if not bundle: return self.send_json({"error":"Este correo no tiene adjuntos"},404)
                safe = bundle["name"].encode("ascii","replace").decode()
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="{safe}"')
                self.send_header("Content-Length", len(bundle["data"]))
                self.send_header("Access-Control-Allow-Origin","*")
                self.end_headers()
                self.wfile.write(bundle["data"])
            except Exception as e: self.send_json({"error":str(e)},500)
        else:
            self.send_json({"error":"Not found"},404)

    def do_POST(self):
        body = self.read_body()

        if self.path == "/api/connect":
            password = body.get("password") or EMAIL_PASS
            if not password: return self.send_json({"error":"Se requiere contraseña"},400)
            try:
                imap = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
                imap.login(EMAIL_USER, password)
                print("✅ Login OK")

                # ── Carga desde caché primero (instantáneo) ──────────────────
                cached = db_get_all_emails()
                if cached:
                    print(f"   ⚡ {len(cached)} correos desde caché")
                    with state_lock:
                        state["imap"]      = imap
                        state["emails"]    = cached
                        state["connected"] = True
                        state["history"]   = []
                        state["password"]  = password
                        state["sync"]      = {"status":"syncing","folder":"","total":0,"done":0}
                    folder_counts = {}
                    for e in cached:
                        folder_counts[e["folder"]] = folder_counts.get(e["folder"],0) + 1
                    # Responder inmediatamente con caché
                    self.send_json({"ok":True,"count":len(cached),
                        "folders":folder_counts,"from_cache":True})
                    # Sync en background
                    def bg_sync():
                        def progress(folder, i, total):
                            with state_lock:
                                state["sync"] = {"status":"syncing","folder":folder,
                                                 "total":total,"done":i}
                        try:
                            emails, _ = load_emails_cached(imap, progress)
                            with state_lock:
                                state["emails"] = emails
                                state["sync"]   = {"status":"done","folder":"",
                                                    "total":len(emails),"done":len(emails)}
                            print(f"✅ Sync completo: {len(emails)} correos")
                        except Exception as e:
                            print(f"⚠️  Error en sync background: {e}")
                            with state_lock:
                                state["sync"]["status"] = "error"
                    threading.Thread(target=bg_sync, daemon=True).start()
                else:
                    # Primera vez: sync completo en foreground (sin caché)
                    print("   🆕 Primera vez — sync completo...")
                    with state_lock:
                        state["sync"] = {"status":"syncing","folder":"","total":0,"done":0}
                    def progress(folder, i, total):
                        with state_lock:
                            state["sync"] = {"status":"syncing","folder":folder,
                                             "total":total,"done":i}
                    emails, folders = load_emails_cached(imap, progress)
                    with state_lock:
                        state["imap"]      = imap
                        state["emails"]    = emails
                        state["connected"] = True
                        state["history"]   = []
                        state["password"]  = password
                        state["sync"]      = {"status":"done","folder":"",
                                               "total":len(emails),"done":len(emails)}
                    folder_counts = {}
                    for e in emails:
                        folder_counts[e["folder"]] = folder_counts.get(e["folder"],0) + 1
                    self.send_json({"ok":True,"count":len(emails),
                        "folders":folder_counts,"from_cache":False})
            except Exception as e:
                print(f"❌ {e}")
                self.send_json({"error":str(e)},401)

        elif self.path == "/api/chat":
            msg = body.get("message","")
            if not msg: return self.send_json({"error":"Mensaje vacío"},400)
            with state_lock:
                if not state["connected"]: return self.send_json({"error":"No conectado"},400)
                emails  = state["emails"]
                history = state["history"]
            prompt_emails, terms, mode = select_emails_for_prompt(emails, history, msg)
            print(f"🤖 {len(prompt_emails)}/{len(emails)} correos → Ollama (modo={mode})")

            # ── Confirmación: no involucrar al modelo, responder directo ──────
            if mode == "confirmacion" and prompt_emails:
                ids = [e["id"] for e in prompt_emails]
                n   = len(ids)
                data = {"action": "delete", "ids": ids,
                        "reason": f"El usuario confirmó eliminar {n} correo{'s' if n!=1 else ''}."}
                raw = json.dumps(data)
                print(f"   ↩️  Confirmación directa — saltando Ollama")
            else:
                prompt = build_prompt(prompt_emails, history, msg, len(emails), mode, terms)
                raw  = call_ollama(prompt)
                data = parse_response(raw) or {"action":"answer",
                    "message":"Sin respuesta del modelo. Intenta con un filtro más específico."}

            with state_lock:
                state["history"].append({"role":"user","content":msg})
                state["history"].append({"role":"assistant","content":raw or ""})
                state["history"] = state["history"][-10:]
            self.send_json(data)

        elif self.path == "/api/delete":
            ids = body.get("ids",[])
            with state_lock:
                if not state["connected"]: return self.send_json({"error":"No conectado"},400)
                emails = state["emails"]
            deleted = delete_emails_by_ids(emails, ids)
            with state_lock:
                state["emails"] = [e for e in state["emails"] if e["id"] not in deleted]
            self.send_json({"deleted":len(deleted),"remaining":len(state["emails"])})

        else:
            self.send_json({"error":"Not found"},404)

# ─── Main ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    init_db()
    port = 8765
    print(f"✉️  Email Agent  —  {EMAIL_USER}")
    print(f"   IA: {OLLAMA_MODEL} · Caché: {DB_PATH}")
    print(f"   Abre http://localhost:{port}\n")
    server = HTTPServer(("localhost", port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Servidor detenido.")
        if state.get("imap"):
            try: state["imap"].logout()
            except: pass
