"""Email message retrieval and parsing helpers."""

import email

from email import policy
from email.header import decode_header

from app.mail.imap_client import open_imap


def decode_str(value):
    if not value:
        return ""
    parts = decode_header(value)
    result = []
    for part, enc in parts:
        if isinstance(part, bytes):
            result.append(part.decode(enc or "utf-8", errors="replace"))
        else:
            result.append(str(part))
    return "".join(result)


def fetch_raw_msg(email_meta):
    """Open an isolated IMAP connection to fetch the full email body."""
    imap = open_imap()
    try:
        folder = email_meta["folder"]
        folder_name = f'"{folder}"'
        status, _ = imap.select(folder_name, readonly=True)
        if status != "OK":
            status, _ = imap.select(folder, readonly=True)
        if status != "OK":
            raise RuntimeError(f"No se pudo seleccionar la carpeta: {folder} (status={status})")
        _, msg_data = imap.uid("FETCH", email_meta["uid"].encode(), "(RFC822)")
        if not msg_data or not isinstance(msg_data[0], tuple):
            raise RuntimeError(f"El correo UID {email_meta['uid']} no existe en {folder}")
        return email.message_from_bytes(msg_data[0][1], policy=policy.default)
    finally:
        try:
            imap.logout()
        except Exception:
            pass


def get_full_email(email_meta):
    msg = fetch_raw_msg(email_meta)
    html_body = text_body = None
    attachments = []
    part_index = 0
    if msg.is_multipart():
        for part in msg.walk():
            ct = part.get_content_type()
            cd = str(part.get("Content-Disposition", ""))
            name = decode_str(part.get_filename() or "")
            if "attachment" in cd or name:
                payload = part.get_payload(decode=True) or b""
                attachments.append({"index": part_index, "name": name or f"adjunto_{part_index}",
                                     "content_type": ct, "size": len(payload)})
                part_index += 1
                continue
            if ct == "text/html" and not html_body:
                cs = part.get_content_charset() or "utf-8"
                try:
                    html_body = part.get_payload(decode=True).decode(cs, errors="replace")
                except Exception:
                    pass
            elif ct == "text/plain" and not text_body:
                cs = part.get_content_charset() or "utf-8"
                try:
                    text_body = part.get_payload(decode=True).decode(cs, errors="replace")
                except Exception:
                    pass
    else:
        ct = msg.get_content_type()
        cs = msg.get_content_charset() or "utf-8"
        try:
            body = msg.get_payload(decode=True).decode(cs, errors="replace")
            if ct == "text/html":
                html_body = body
            else:
                text_body = body
        except Exception:
            pass
    return {"id": email_meta["id"],
            "from": decode_str(msg.get("From", email_meta["from"])),
            "to": decode_str(msg.get("To", email_meta.get("to", ""))),
            "cc": decode_str(msg.get("Cc", "")),
            "subject": decode_str(msg.get("Subject", email_meta["subject"])),
            "date": msg.get("Date", email_meta["date"]),
            "folder": email_meta["folder"],
            "html_body": html_body, "text_body": text_body, "attachments": attachments}
