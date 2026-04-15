// ── Export ────────────────────────────────────────────────────────────
function toggleExportMenu(e) {
  e.stopPropagation();
  document.getElementById('export-menu').classList.toggle('open');
}
document.addEventListener('click', () =>
  document.getElementById('export-menu')?.classList.remove('open'));

function getVisibleEmails() {
  // Exporta los correos actualmente visibles (filtrados o todos)
  const searchVal = document.getElementById('search-input')?.value || '';
  let base = aiFilterIds !== null
    ? allEmails.filter(e => aiFilterIds.includes(e.id))
    : (currentFolder === 'ALL' ? allEmails : allEmails.filter(e => e.folder === currentFolder));
  if (searchVal) base = base.filter(e => emailMatchesSearch(e, searchVal));
  return sortEmails(base);
}

function getSelectedEmails() {
  return sortEmails(allEmails.filter(e => selectedEmailIds.has(e.id)));
}

function getExportEmails() {
  return selectedEmailIds.size ? getSelectedEmails() : getVisibleEmails();
}

function downloadFile(content, filename, mime) {
  const blob = new Blob([content], { type: mime });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}

function exportEmails(format) {
  document.getElementById('export-menu').classList.remove('open');
  const emails = getExportEmails();
  if (!emails.length) { alert('No hay correos para exportar.'); return; }
  const ts = new Date().toISOString().slice(0,10);

  if (format === 'csv') {
    const header = 'id,carpeta,de,para,asunto,fecha';
    const escape = v => `"${(v||'').replace(/"/g,'""')}"`;
    const rows = emails.map(e =>
      [e.id, e.folder, e.from, e.to||'', e.subject, e.date].map(escape).join(','));
    downloadFile([header, ...rows].join('\n'), `correos-${ts}.csv`, 'text/csv;charset=utf-8');
  } else if (format === 'json') {
    downloadFile(JSON.stringify(emails, null, 2), `correos-${ts}.json`, 'application/json');
  } else {
    const lines = emails.map(e =>
      `De: ${e.from}\nPara: ${e.to||'-'}\nAsunto: ${e.subject}\nCarpeta: ${e.folder}\nFecha: ${e.date}\n${'─'.repeat(60)}`);
    downloadFile(lines.join('\n\n'), `correos-${ts}.txt`, 'text/plain;charset=utf-8');
  }
}
