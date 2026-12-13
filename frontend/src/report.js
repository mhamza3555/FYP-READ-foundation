// Quote every field and prevent spreadsheet formulas in user-supplied labels.
function field(value) {
  const text = String(value ?? "");
  const protect = typeof value === "string" && /^\s*[=+@-]/.test(text);
  return '"' + (protect ? "'" : "") + text.replaceAll('"', '""') + '"';
}

export function exportCsv(name, rows) {
  const csv = rows.map(row => row.map(field).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "READ-" + name + "-" + new Date().toISOString().slice(0, 10) + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
