function updateSelectionUi() {
  const btn = document.getElementById("delete-selected-btn");
  const exportBtn = document.getElementById("export-btn");
  if (!btn) return;
  const count = selectedEmailIds.size;
  btn.disabled = count === 0;
  btn.textContent = count ? `Borrar (${count})` : "Borrar";
  if (exportBtn) {
    exportBtn.textContent = count ? `↧ Exportar (${count})` : "↧ Exportar";
    exportBtn.title = count
      ? "Exportar solo los correos seleccionados"
      : "Exportar los correos visibles";
  }
}

function pruneSelectedEmails() {
  const existing = new Set(allEmails.map(e => e.id));
  selectedEmailIds = new Set([...selectedEmailIds].filter(id => existing.has(id)));
  updateSelectionUi();
}

function toggleEmailSelection(id, checked) {
  if (checked) selectedEmailIds.add(id);
  else selectedEmailIds.delete(id);
  const item = document.querySelector(`.email-item[data-id="${id}"]`);
  if (item) item.classList.toggle("selected", checked);
  updateSelectionUi();
}
