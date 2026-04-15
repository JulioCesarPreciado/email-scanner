"""Email deletion helpers."""

from app.mail.imap_client import open_imap
from app.storage.database import db_delete_by_ids


def delete_emails_by_ids(emails, ids_to_delete):
    """Open a dedicated IMAP connection to avoid reusing an expired sync socket."""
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
            imap.expunge()
            db_delete_by_ids(deleted)
    finally:
        try:
            imap.logout()
        except Exception:
            pass
    return deleted
