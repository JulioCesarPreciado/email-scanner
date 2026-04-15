function normalizeSearchText(value) {
  return (value || "").toString().normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

function parseEmailDate(value) {
  if (!value) return null;
  const parsed = new Date(value);
  return isNaN(parsed) ? null : parsed;
}

function formatEmailDate(value, options = { day: "2-digit", month: "short", year: "numeric" }) {
  const parsed = parseEmailDate(value);
  return parsed ? parsed.toLocaleDateString("es", options) : (value || "");
}

function dateSearchText(value) {
  const parsed = parseEmailDate(value);
  if (!parsed) return normalizeSearchText(value);
  const year = parsed.getFullYear();
  const month = String(parsed.getMonth() + 1).padStart(2, "0");
  const day = String(parsed.getDate()).padStart(2, "0");
  return normalizeSearchText([
    value,
    `${year}-${month}-${day}`,
    `${year}-${month}`,
    `${day}/${month}/${year}`,
    `${month}/${day}/${year}`,
    `${day}-${month}-${year}`,
    `${month}-${day}-${year}`,
    parsed.toLocaleDateString("es", { day: "2-digit", month: "short", year: "numeric" }),
    parsed.toLocaleDateString("es", { day: "2-digit", month: "long", year: "numeric" }),
    parsed.toLocaleDateString("es", { month: "long", year: "numeric" }),
    String(year)
  ].join(" "));
}

function emailMatchesSearch(e, query) {
  const q = normalizeSearchText(query);
  if (!q) return true;
  return normalizeSearchText(`${e.from} ${e.to || ""} ${e.subject} ${e.folder}`).includes(q)
    || dateSearchText(e.date).includes(q);
}

function sortEmails(emails) {
  return [...emails].sort((a, b) => {
    const da = parseEmailDate(a.date)?.getTime() || 0;
    const db = parseEmailDate(b.date)?.getTime() || 0;
    if (da !== db) return currentSort === "oldest" ? da - db : db - da;
    return currentSort === "oldest" ? a.id - b.id : b.id - a.id;
  });
}
