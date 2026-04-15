"""SQLite persistence for cached email metadata."""

import sqlite3
from datetime import datetime, timezone

from app.config import DB_PATH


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
    if not uids:
        return
    placeholders = ",".join("?" * len(uids))
    with db_connect() as con:
        con.execute(f"DELETE FROM emails WHERE folder=? AND uid IN ({placeholders})",
                    [folder] + list(uids))


def db_delete_by_ids(ids):
    if not ids:
        return
    placeholders = ",".join("?" * len(ids))
    with db_connect() as con:
        con.execute(f"DELETE FROM emails WHERE id IN ({placeholders})", ids)
