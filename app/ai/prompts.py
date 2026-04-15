"""Prompt builders for local email assistance."""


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
