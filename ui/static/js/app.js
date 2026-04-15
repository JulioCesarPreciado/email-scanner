let allEmails = [], currentFolder = "ALL", pendingDeleteIds = [], aiFilterIds = null;
let currentSort = "newest";
let selectedEmailIds = new Set();


// ── Init ──────────────────────────────────────────────────────────────────────
window.onload = async () => {
  const res = await fetch(`${API}/api/status`).catch(() => null);
  if (res?.ok) {
    const d = await res.json();
    document.getElementById("login-user").value = d.email || "";
    if (d.connected) { await loadEmails(); hideOverlay(); }
  }
};

// Refrescar al volver a esta pestaña (por si se eliminó desde email.html)
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && allEmails.length > 0) loadEmails();
});

// ── Connect ───────────────────────────────────────────────────────────────────
async function connect() {
  const pass = document.getElementById("login-pass").value.trim();
  if (!pass) return;
  const btn = document.getElementById("connect-btn");
  const err = document.getElementById("login-error");
  const bar = document.getElementById("loading-bar");
  btn.disabled = true; btn.textContent = "Conectando...";
  err.classList.add("hidden"); bar.classList.remove("hidden");
  try {
    const res = await fetch(`${API}/api/connect`, {
      method: "POST", headers: {"Content-Type":"application/json"},
      body: JSON.stringify({ password: pass })
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || "Error de conexión");
    allEmails = [];
    await loadEmails();
    hideOverlay();
    if (d.from_cache) startSyncPolling();
  } catch(e) {
    err.textContent = e.message; err.classList.remove("hidden");
    btn.disabled = false; btn.textContent = "Conectar";
    bar.classList.add("hidden");
  }
}

let syncPollTimer = null;
function startSyncPolling() {
  const bar   = document.getElementById("sync-bar");
  const label = document.getElementById("sync-label");
  const fill  = document.getElementById("sync-fill");
  const pct   = document.getElementById("sync-pct");
  bar.classList.add("active");

  async function poll() {
    try {
      const res = await fetch(`${API}/api/sync_progress`);
      const d   = await res.json();

      if (d.status === "syncing") {
        const folder = d.folder || "";
        if (d.total > 0) {
          const p = Math.round((d.done / d.total) * 100);
          fill.classList.remove("indeterminate");
          fill.style.width = p + "%";
          label.textContent = `Sincronizando carpeta ${d.done + 1}/${d.total}: ${folder}`;
          pct.textContent   = "";
        } else {
          fill.classList.add("indeterminate");
          label.textContent = folder ? `Sincronizando: ${folder}` : "Conectando con el servidor...";
          pct.textContent   = "";
        }
        syncPollTimer = setTimeout(poll, 800);

      } else if (d.status === "done") {
        fill.classList.remove("indeterminate");
        fill.style.width = "100%";
        label.textContent = `✅ Sincronización completa — ${d.total} correos`;
        pct.textContent   = "";
        // Refrescar lista con datos actualizados
        await loadEmails();
        setTimeout(() => bar.classList.remove("active"), 2500);

      } else if (d.status === "error") {
        label.textContent = "⚠️ Error en sincronización (los correos del caché siguen disponibles)";
        pct.textContent   = "";
        setTimeout(() => bar.classList.remove("active"), 4000);
      } else {
        // idle u otro estado — detener
        bar.classList.remove("active");
      }
    } catch(e) {
      bar.classList.remove("active");
    }
  }
  poll();
}

function hideOverlay() {
  document.getElementById("overlay").classList.add("hidden");
  document.getElementById("send-btn").disabled = false;
  document.getElementById("conn-dot").classList.add("on");
}

// Polling del sync background — refresca la lista cuando el servidor termina
let syncPoller = null;
function startSyncPolling() {
  if (syncPoller) clearInterval(syncPoller);
  syncPoller = setInterval(async () => {
    try {
      const res = await fetch(`${API}/api/sync_progress`);
      const d = await res.json();
      if (d.status === 'done') {
        clearInterval(syncPoller);
        syncPoller = null;
        await loadEmails(); // refresca lista con datos actualizados
      }
    } catch(e) { clearInterval(syncPoller); syncPoller = null; }
  }, 2000); // cada 2 segundos
}

// ── Emails ────────────────────────────────────────────────────────────────────
async function loadEmails() {
  const res = await fetch(`${API}/api/emails`);
  const d = await res.json();
  allEmails = d.emails || [];
  pruneSelectedEmails();
  updateStats();
  buildFolderList();
  // Re-aplicar filtro activo en vez de resetear la vista
  reapplyActiveFilter();
}

function reapplyActiveFilter() {
  const searchVal = document.getElementById('search-input')?.value || '';
  if (aiFilterIds !== null) {
    // Filtro IA activo — actualizar con los IDs que siguen existiendo
    const stillExist = aiFilterIds.filter(id => allEmails.some(e => e.id === id));
    if (stillExist.length > 0) {
      aiFilterIds = stillExist;
      const subset = allEmails.filter(e => stillExist.includes(e.id));
      document.getElementById('filter-label').textContent =
        `🤖 ${subset.length} correo${subset.length !== 1 ? 's' : ''} filtrado${subset.length !== 1 ? 's' : ''} por IA`;
      renderEmails(searchVal ? subset.filter(e => emailMatchesSearch(e, searchVal)) : subset);
    } else {
      // Todos los correos filtrados ya no existen (fueron eliminados)
      clearAiFilter();
    }
  } else if (searchVal) {
    // Búsqueda manual activa
    filterEmails(searchVal);
  } else {
    // Sin filtro — mostrar carpeta actual
    const base = currentFolder === 'ALL' ? allEmails : allEmails.filter(e => e.folder === currentFolder);
    renderEmails(base);
  }
}

function updateStats() {
  const chip = document.getElementById("stat-chip");
  chip.textContent = `${allEmails.length} correos`;
  chip.classList.remove("hidden");
  document.getElementById("refresh-btn").classList.remove("hidden");
  const badge = document.getElementById("account-badge");
  badge.textContent = document.getElementById("login-user").value || "conectado";
}

async function refreshEmails() {
  const btn = document.getElementById("refresh-btn");
  btn.textContent = "↺ Cargando...";
  btn.disabled = true;
  await loadEmails();
  btn.textContent = "↺ Recargar";
  btn.disabled = false;
}

// Auto-refresh cada 60 segundos cuando está conectado
setInterval(() => { if (allEmails.length > 0) loadEmails(); }, 60000);
