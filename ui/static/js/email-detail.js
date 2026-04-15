const params = new URLSearchParams(location.search);
const emailId = params.get("id");
let emailData = null;
let currentMode = "html";

window.onload = () => { if (emailId !== null) loadEmail(emailId); else showError("ID de correo no especificado"); };

async function loadEmail(id) {
  try {
    const res = await fetch(`${API}/api/email?id=${id}`);
    if (!res.ok) { const d = await res.json(); throw new Error(d.error || "Error"); }
    emailData = await res.json();
    render(emailData);
  } catch(e) {
    showError(`No se pudo cargar el correo: ${e.message}`);
  }
}

function render(d) {
  document.getElementById("skeleton").style.display = "none";
  document.getElementById("content").style.display = "block";
  document.getElementById("del-btn").style.display = "block";
  document.getElementById("exp-wrap").style.display = "block";

  const subj = d.subject || "(sin asunto)";
  document.title = subj;
  document.getElementById("top-subject").textContent = subj;
  document.getElementById("subject").textContent = subj;
  document.getElementById("from").innerHTML = `<strong>${d.from}</strong>`;
  document.getElementById("to").textContent = d.to || "—";
  document.getElementById("date").textContent = d.date ? new Date(d.date).toLocaleString("es") : d.date;
  document.getElementById("folder-tag").textContent = `📁 ${d.folder}`;

  if (d.cc) {
    document.getElementById("cc").textContent = d.cc;
    document.getElementById("cc-row").style.display = "flex";
  }
  if (d.attachments?.length) {
    const el = document.getElementById("attachments");
    el.style.display = "flex";
    el.innerHTML = `<span style="font-size:11px;color:var(--text-muted);margin-right:4px">📎 Adjuntos:</span>
      <a class="attach-zip-btn" href="${API}/api/attachments.zip?id=${d.id}" download>
        ZIP · todos
      </a>` +
      d.attachments.map(a => {
        const sizeStr = a.size > 1048576
          ? (a.size/1048576).toFixed(1) + " MB"
          : a.size > 1024 ? (a.size/1024).toFixed(0) + " KB" : a.size + " B";
        return `<a class="attach-chip"
          href="${API}/api/attachment?id=${d.id}&index=${a.index}"
          download="${a.name}" target="_blank">
          📄 ${a.name} <span class="attach-size">${sizeStr}</span>
        </a>`;
      }).join("");
  }

  // Modo HTML
  if (d.html_body) {
    const frame = document.getElementById("html-frame");
    // Inyectamos estilos base para que el fondo sea blanco limpio
    const styledHtml = `<base target="_blank"><style>body{font-family:sans-serif;font-size:14px;line-height:1.6;padding:16px;color:#111}a{color:#0066cc}</style>${d.html_body}`;
    frame.srcdoc = styledHtml;
    frame.onload = () => {
      // Ajustar altura al contenido
      try {
        frame.style.height = frame.contentDocument.body.scrollHeight + 32 + "px";
      } catch(e) {}
    };
  } else {
    document.getElementById("btn-html").style.display = "none";
    setMode("text");
  }

  // Modo texto
  if (d.text_body) {
    document.getElementById("text-view").textContent = d.text_body;
  } else if (!d.html_body) {
    document.getElementById("text-view").textContent = "(Sin contenido)";
  }
}

function setMode(mode) {
  currentMode = mode;
  document.getElementById("html-frame").style.display = mode === "html" ? "block" : "none";
  document.getElementById("text-view").style.display  = mode === "text" ? "block" : "none";
  document.getElementById("btn-html").classList.toggle("active", mode === "html");
  document.getElementById("btn-text").classList.toggle("active", mode === "text");
}

async function deleteThis() {
  if (!emailData) return;
  if (!confirm(`¿Eliminar este correo?\n\n"${emailData.subject}"`)) return;
  try {
    const res = await fetch(`${API}/api/delete`, {
      method: "POST", headers: {"Content-Type":"application/json"},
      body: JSON.stringify({ ids: [emailData.id] })
    });
    const d = await res.json();
    if (d.deleted > 0) {
      // Cerrar la pestaña — el correo ya no existe
      window.close();
      // Fallback si window.close() no funciona (pestaña no abierta por script)
      setTimeout(() => {
        document.body.innerHTML = `<div style="font-family:monospace;padding:40px;background:#080b10;color:#00e5c8;font-size:14px">
          ✅ Correo eliminado.<br><br>
          <a href="/" style="color:#00e5c8">← Volver al inicio</a>
        </div>`;
      }, 100);
    }
    else alert("❌ No se pudo eliminar");
  } catch(e) { alert(`Error: ${e.message}`); }
}

function showError(msg) {
  document.getElementById("skeleton").style.display = "none";
  document.getElementById("error-view").style.display = "block";
  document.getElementById("error-view").textContent = `❌ ${msg}`;
}

// ── Export ────────────────────────────────────────────────────
function toggleExpMenu(e) {
  e.stopPropagation();
  document.getElementById('exp-menu').classList.toggle('open');
}
document.addEventListener('click', () =>
  document.getElementById('exp-menu')?.classList.remove('open'));

function downloadFile(content, filename, mime) {
  // BOM para UTF-8 — necesario para que Excel y Mail abran bien con acentos
  const bom = mime.includes('text') ? '\uFEFF' : '';
  const blob = new Blob([bom + content], { type: mime });
  const url  = URL.createObjectURL(blob);
  const a    = document.createElement('a');
  a.href     = url;
  a.download = filename;
  // Insertar en el DOM es necesario para Safari y Firefox
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  // Revocar después de que el navegador procese la descarga
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function safeFilename(str) {
  const clean = (str || '').replace(/[<>:"/\\|?*\x00-\x1f]/g, '').trim().slice(0, 60);
  return clean || 'correo';
}

function exportEmail(format) {
  document.getElementById('exp-menu').classList.remove('open');
  if (!emailData) return;
  const d = emailData;
  const filename = safeFilename(d.subject);

  if (format === 'txt') {
    const sep = '─'.repeat(60);
    const body = d.text_body || d.html_body?.replace(/<[^>]+>/g, '') || '(sin contenido)';
    const content = [
      `Asunto : ${d.subject}`,
      `De     : ${d.from}`,
      `Para   : ${d.to || '-'}`,
      d.cc ? `CC     : ${d.cc}` : null,
      `Fecha  : ${d.date}`,
      `Carpeta: ${d.folder}`,
      sep, '', body
    ].filter(l => l !== null).join('\n');
    downloadFile(content, `${filename}.txt`, 'text/plain;charset=utf-8');

  } else if (format === 'html') {
    const body = d.html_body || `<pre>${(d.text_body || '').replace(/</g,'&lt;')}</pre>`;
    const content = `<!DOCTYPE html><html><head><meta charset="utf-8">
<title>${d.subject}</title>
<style>body{font-family:sans-serif;max-width:820px;margin:40px auto;color:#111}
table{border-collapse:collapse;margin-bottom:24px}td{padding:4px 12px 4px 0;vertical-align:top}
.label{color:#666;white-space:nowrap}hr{border:none;border-top:1px solid #ddd}</style>
</head><body>
<table>
  <tr><td class="label">Asunto</td><td><strong>${d.subject}</strong></td></tr>
  <tr><td class="label">De</td><td>${d.from}</td></tr>
  <tr><td class="label">Para</td><td>${d.to||'-'}</td></tr>
  ${d.cc?`<tr><td class="label">CC</td><td>${d.cc}</td></tr>`:''}
  <tr><td class="label">Fecha</td><td>${d.date}</td></tr>
  <tr><td class="label">Carpeta</td><td>${d.folder}</td></tr>
</table><hr><br>${body}</body></html>`;
    downloadFile(content, `${filename}.html`, 'text/html;charset=utf-8');

  } else if (format === 'eml') {
    // Formato EML — se puede abrir en Mail, Thunderbird, Outlook
    const isHtml = !!d.html_body;
    const body   = isHtml
      ? d.html_body
      : (d.text_body || '(sin contenido)');
    const contentType = isHtml
      ? 'text/html; charset=utf-8'
      : 'text/plain; charset=utf-8';
    const content = [
      `From: ${d.from}`,
      `To: ${d.to || ''}`,
      d.cc ? `Cc: ${d.cc}` : null,
      `Subject: ${d.subject}`,
      `Date: ${d.date}`,
      `MIME-Version: 1.0`,
      `Content-Type: ${contentType}`,
      `Content-Transfer-Encoding: 8bit`,
      '', body
    ].filter(l => l !== null).join('\r\n');
    downloadFile(content, `${filename}.eml`, 'message/rfc822');
  }
}
