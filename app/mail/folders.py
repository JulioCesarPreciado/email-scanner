"""Folder discovery and SQLite-backed metadata sync."""

import email
import re

from app.mail.messages import decode_str
from app.storage.database import (
    db_connect,
    db_delete_by_uids,
    db_get_all_emails,
    db_get_folder_uids,
    db_get_uidvalidity,
    db_set_uidvalidity,
    db_upsert_emails,
)


def discover_folders(imap):
    _, folder_list = imap.list()
    folders = []
    for item in folder_list:
        if not item:
            continue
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
    if status != "OK":
        return None, 0
    for item in data:
        if isinstance(item, bytes) and item.startswith(b"[UIDVALIDITY"):
            try:
                return item.split()[0].decode().strip("[]").split("UIDVALIDITY")[1], 0
            except Exception:
                pass
    _, resp = imap.response("UIDVALIDITY")
    uv = resp[0].decode() if resp and resp[0] else "0"
    _, cnt = imap.search(None, "ALL")
    total = len(cnt[0].split()) if cnt and cnt[0] else 0
    return uv, total


def sync_folder(imap, folder, progress_cb=None):
    """
    Sincroniza una carpeta con caché SQLite.
    - Si UIDVALIDITY cambió, borra caché de esa carpeta y re-sincroniza completo.
    - Si es igual, solo trae UIDs nuevos y elimina los borrados.
    """
    folder_name = f'"{folder}"'
    status, _ = imap.select(folder_name, readonly=True)
    if status != "OK":
        stale = db_get_folder_uids(folder)
        if stale:
            print(f"   🗑️  {folder}: ya no existe, eliminando {len(stale)} correos del caché")
            db_delete_by_uids(folder, stale)
            with db_connect() as con:
                con.execute("DELETE FROM sync_meta WHERE folder=?", (folder,))
        return 0

    _, resp = imap.response("UIDVALIDITY")
    server_uv = resp[0].decode().strip() if resp and resp[0] else "0"

    _, data = imap.uid("SEARCH", None, "ALL")
    server_uids = set(data[0].decode().split()) if data and data[0].strip() else set()

    cached_uv = db_get_uidvalidity(folder)
    if cached_uv != server_uv:
        print(f"   🔄 {folder}: UIDVALIDITY cambió ({cached_uv}→{server_uv}), resync completo")
        db_delete_by_uids(folder, db_get_folder_uids(folder))
        cached_uids = set()
    else:
        cached_uids = db_get_folder_uids(folder)

    deleted_uids = cached_uids - server_uids
    if deleted_uids:
        print(f"   🗑️  {folder}: {len(deleted_uids)} correos eliminados del caché")
        db_delete_by_uids(folder, deleted_uids)

    new_uids = list(server_uids - cached_uids)
    if not new_uids:
        db_set_uidvalidity(folder, server_uv)
        return 0

    print(f"   📥 {folder}: {len(new_uids)} correos nuevos a descargar (de {len(server_uids)} total)")

    batch_size = 200
    rows = []
    for i in range(0, len(new_uids), batch_size):
        chunk = new_uids[i:i + batch_size]
        uid_str = ",".join(chunk)
        try:
            _, msg_data = imap.uid("FETCH", uid_str,
                                   "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE TO)])")
        except Exception as e:
            print(f"   ⚠️  Error fetch batch {folder}: {e}")
            continue

        uid_iter = iter(chunk)
        for item in msg_data:
            if not isinstance(item, tuple):
                continue
            try:
                msg = email.message_from_bytes(item[1])
                meta = item[0].decode() if isinstance(item[0], bytes) else str(item[0])
                match = re.search(r"UID\s+(\d+)", meta, re.I)
                uid = match.group(1) if match else next(uid_iter, "0")
                rows.append((
                    uid, folder,
                    decode_str(msg.get("From", "")),
                    decode_str(msg.get("To", "")),
                    decode_str(msg.get("Subject", "(sin asunto)")),
                    msg.get("Date", ""),
                ))
            except Exception:
                pass

        if progress_cb:
            progress_cb(min(i + batch_size, len(new_uids)), len(new_uids))

    db_upsert_emails(rows)
    db_set_uidvalidity(folder, server_uv)
    return len(rows)


def load_emails_cached(imap, progress_cb=None):
    folders = discover_folders(imap)
    print(f"   Carpetas: {folders}")
    server_folder_set = set(folders)

    with db_connect() as con:
        cached_folders = {r[0] for r in con.execute("SELECT DISTINCT folder FROM emails").fetchall()}
    stale_folders = cached_folders - server_folder_set
    for stale_folder in stale_folders:
        stale_uids = db_get_folder_uids(stale_folder)
        if stale_uids:
            print(f"   🗑️  {stale_folder}: carpeta eliminada del servidor, borrando {len(stale_uids)} correos del caché")
            db_delete_by_uids(stale_folder, stale_uids)
            with db_connect() as con:
                con.execute("DELETE FROM sync_meta WHERE folder=?", (stale_folder,))

    total_new = 0
    for i, folder in enumerate(folders):
        if progress_cb:
            progress_cb(folder, i, len(folders))
        try:
            total_new += sync_folder(imap, folder)
        except Exception as e:
            print(f"   ⚠️  {folder}: {e}")
    emails = db_get_all_emails()
    print(f"   ✅ {len(emails)} correos en caché ({total_new} nuevos esta sesión)")
    return emails, folders
