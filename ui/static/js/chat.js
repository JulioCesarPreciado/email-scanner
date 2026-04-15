// ── Chat ──────────────────────────────────────────────────────────────────────
function handleKey(e) {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
}
function autoResize(el) {
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 120) + "px";
}

async function sendMessage() {
  const input = document.getElementById("chat-input");
  const msg = input.value.trim();
  if (!msg) return;
  input.value = ""; input.style.height = "auto";
  appendMessage("user", msg);
  const thinking = appendThinking();

  try {
    const res = await fetch(`${API}/api/chat`, {
      method: "POST", headers: {"Content-Type":"application/json"},
      body: JSON.stringify({ message: msg })
    });
    const d = await res.json();
    thinking.remove();

    if (d.action === "list") {
      pendingDeleteIds = d.ids || [];
      applyAiFilter(d.ids || []);
      appendListResponse(d.summary, d.ids);
    } else if (d.action === "delete") {
      pendingDeleteIds = d.ids || [];
      applyAiFilter(d.ids || []);
      appendDeleteConfirm(d.reason, d.ids);
    } else {
      appendMessage("ai", d.message || d.error || "Sin respuesta");
    }
  } catch(e) {
    thinking.remove();
    appendMessage("ai", "❌ Error de conexión con el servidor.");
  }
}

function highlightEmails(ids) {
  document.querySelectorAll(".email-item").forEach(el => {
    el.classList.toggle("marked-delete", ids.includes(parseInt(el.dataset.id)));
  });
}

function appendMessage(role, text) {
  const chat = document.getElementById("chat-messages");
  const div = document.createElement("div");
  div.className = `msg msg-${role === "user" ? "user" : "ai"}`;
  div.innerHTML = `
    <div class="msg-label">${role === "user" ? "tú" : "agente"}</div>
    <div class="msg-bubble">${text.replace(/\n/g, "<br>")}</div>`;
  chat.appendChild(div);
  chat.scrollTop = chat.scrollHeight;
  return div;
}

function appendThinking() {
  const chat = document.getElementById("chat-messages");
  const div = document.createElement("div");
  div.className = "msg msg-ai";
  div.innerHTML = `<div class="msg-label">agente</div>
    <div class="msg-bubble thinking"><div class="dot"></div><div class="dot"></div><div class="dot"></div></div>`;
  chat.appendChild(div);
  chat.scrollTop = chat.scrollHeight;
  return div;
}

function appendListResponse(summary, ids) {
  const chat = document.getElementById("chat-messages");
  const div = document.createElement("div");
  div.className = "msg msg-ai";
  const emails = allEmails.filter(e => (ids || []).includes(e.id));
  const cards = emails.slice(0, 10).map(e => `
    <div class="email-card">
      <div class="ec-from">${e.from.replace(/<.*>/, "").trim() || e.from}</div>
      <div class="ec-subject">${e.subject}</div>
      <div class="ec-meta">${e.folder} · ${formatEmailDate(e.date)}</div>
    </div>`).join("");
  const more = emails.length > 10 ? `<div style="font-size:11px;color:var(--text-muted);font-family:var(--mono);padding:4px 0">... y ${emails.length - 10} más</div>` : "";
  div.innerHTML = `<div class="msg-label">agente</div>
    <div class="msg-bubble">${summary}<div class="email-cards">${cards}${more}</div></div>`;
  chat.appendChild(div);
  chat.scrollTop = chat.scrollHeight;
}

function appendDeleteConfirm(reason, ids) {
  const chat = document.getElementById("chat-messages");
  const div = document.createElement("div");
  div.className = "msg msg-ai";
  const n = (ids || []).length;
  div.innerHTML = `<div class="msg-label">agente</div>
    <div class="msg-bubble">${reason}
      <div class="confirm-box">
        <p>⚠️ Se eliminarán <strong>${n} correos</strong>. Esta acción no se puede deshacer.</p>
        <div class="confirm-btns">
          <button class="btn-confirm" onclick="confirmDelete(${JSON.stringify(ids)}, this)">Sí, eliminar</button>
          <button class="btn-cancel" onclick="cancelDelete(this)">Cancelar</button>
        </div>
      </div>
    </div>`;
  chat.appendChild(div);
  chat.scrollTop = chat.scrollHeight;
}

async function confirmDelete(ids, btn) {
  btn.disabled = true; btn.textContent = "Eliminando...";
  try {
    const res = await fetch(`${API}/api/delete`, {
      method: "POST", headers: {"Content-Type":"application/json"},
      body: JSON.stringify({ ids })
    });
    const d = await res.json();
    btn.closest(".confirm-box").remove();
    appendMessage("ai", `✅ ${d.deleted} correos eliminados. Quedan ${d.remaining} en total.`);
    pendingDeleteIds = [];
    clearAiFilter();
    await loadEmails();
  } catch(e) {
    appendMessage("ai", "❌ Error al eliminar correos.");
  }
}

async function deleteSelectedEmails() {
  const ids = [...selectedEmailIds];
  if (!ids.length) return;
  if (!confirm(`Se eliminarán ${ids.length} correo${ids.length !== 1 ? "s" : ""}. ¿Continuar?`)) return;

  const btn = document.getElementById("delete-selected-btn");
  btn.disabled = true;
  btn.textContent = "Borrando...";
  try {
    const res = await fetch(`${API}/api/delete`, {
      method: "POST", headers: {"Content-Type":"application/json"},
      body: JSON.stringify({ ids })
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || "Error al eliminar");
    selectedEmailIds.clear();
    pendingDeleteIds = pendingDeleteIds.filter(id => !ids.includes(id));
    appendMessage("ai", `✅ ${d.deleted} correos eliminados. Quedan ${d.remaining} en total.`);
    await loadEmails();
  } catch(e) {
    appendMessage("ai", `❌ ${e.message || "Error al eliminar correos."}`);
  } finally {
    updateSelectionUi();
  }
}

function cancelDelete(btn) {
  btn.closest(".confirm-box").remove();
  clearAiFilter();
  appendMessage("ai", "↩️ Cancelado. No se eliminó nada.");
}
