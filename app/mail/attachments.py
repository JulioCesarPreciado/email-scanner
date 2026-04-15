"""Attachment download helpers."""

import io
import os
import re
import zipfile

from app.mail.messages import decode_str, fetch_raw_msg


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
