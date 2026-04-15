function buildFolderList() {
  const counts = { ALL: allEmails.length };
  allEmails.forEach(e => { counts[e.folder] = (counts[e.folder] || 0) + 1; });
  const container = document.getElementById("folder-list");
  const icons = { INBOX:"📥", Sent:"📤", Drafts:"📝", Spam:"🚫", Trash:"🗑️", Junk:"⚠️" };
  container.innerHTML = Object.entries(counts).map(([f, c]) =>
    `<div class="folder-item${f === currentFolder?' active':''}" data-folder="${f}" onclick="filterFolder('${f}')">
      ${icons[f]||'📁'} ${f} <span class="folder-count" id="count-${f}">${c}</span>
    </div>`
  ).join("");
}

function filterFolder(folder) {
  currentFolder = folder;
  aiFilterIds = null;  // limpiar filtro IA al cambiar carpeta
  document.getElementById('filter-bar').classList.remove('active');
  document.querySelectorAll(".folder-item").forEach(el =>
    el.classList.toggle("active", el.dataset.folder === folder));
  const filtered = folder === "ALL" ? allEmails : allEmails.filter(e => e.folder === folder);
  const searchVal = document.getElementById('search-input')?.value || '';
  renderEmails(searchVal ? filtered.filter(e => emailMatchesSearch(e, searchVal)) : filtered);
}

function filterEmails(q) {
  const base = aiFilterIds
    ? allEmails.filter(e => aiFilterIds.includes(e.id))
    : (currentFolder === "ALL" ? allEmails : allEmails.filter(e => e.folder === currentFolder));
  renderEmails(q ? base.filter(e => emailMatchesSearch(e, q)) : base);
}

function setDateSort(value) {
  currentSort = value;
  reapplyActiveFilter();
}

function applyAiFilter(ids) {
  aiFilterIds = ids;
  const subset = allEmails.filter(e => ids.includes(e.id));
  document.getElementById('filter-label').textContent = `🤖 ${subset.length} correo${subset.length !== 1 ? 's' : ''} filtrado${subset.length !== 1 ? 's' : ''} por IA`;
  document.getElementById('filter-bar').classList.add('active');
  renderEmails(subset);
}

function clearAiFilter() {
  aiFilterIds = null;
  pendingDeleteIds = [];
  document.getElementById('filter-bar').classList.remove('active');
  document.getElementById('search-input').value = '';
  const base = currentFolder === "ALL" ? allEmails : allEmails.filter(e => e.folder === currentFolder);
  renderEmails(base);
}

function renderEmails(emails) {
  const el = document.getElementById("email-list");
  if (!emails.length) {
    el.innerHTML = `<div style="padding:40px;text-align:center;color:var(--text-muted);font-size:13px;">Sin correos</div>`;
    updateSelectionUi();
    return;
  }
  el.innerHTML = sortEmails(emails).map(e => {
    const marked = pendingDeleteIds.includes(e.id);
    const checked = selectedEmailIds.has(e.id);
    const dateStr = formatEmailDate(e.date);
    const fromShort = e.from.replace(/<.*>/, "").trim() || e.from;
    return `<div class="email-item${marked?' marked-delete':''}${checked?' selected':''}" data-id="${e.id}"
      onclick="window.open('/email?id=${e.id}','_blank')"
      title="Clic para abrir · ${e.subject}"
      style="cursor:pointer">
      <div style="display:grid;grid-template-columns:20px minmax(0,1fr);gap:8px;align-items:start">
        <input class="email-check" type="checkbox" ${checked ? "checked" : ""}
          onclick="event.stopPropagation()"
          onchange="toggleEmailSelection(${e.id}, this.checked)">
        <div class="ei-main">
          <div class="ei-row1">
            <span class="ei-from" title="${e.from}">${fromShort}</span>
            <span class="ei-date">${dateStr}</span>
          </div>
          <div class="ei-subject">${e.subject}</div>
          <div class="ei-folder">${e.folder} <span style="color:var(--text-muted);float:right;font-size:10px">↗</span></div>
        </div>
      </div>
    </div>`;
  }).join("");
  updateSelectionUi();
}
