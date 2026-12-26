import { useEffect, useState, useRef } from "react";

const url = "/api/imports/simulation";
const count = n => n.toLocaleString();

async function totals(signal) {
  const res = await fetch(url, { signal, cache: "no-store" });
  if (!res.ok) throw new Error("Unable to read simulation totals.");
  return res.json();
}

export default function SimulationImport({ busy, setBusy }) {
  const [file, select] = useState(null);
  const [summary, setSummary] = useState(null);
  const [progress, setProgress] = useState(null);
  const [error, setError] = useState("");
  const [confirmed, confirm] = useState(false);
  const [validated, validate] = useState(null);
  const controller = useRef(null);
  const active = busy === "scan" || busy === "bulk";

  useEffect(() => {
    const initial = new AbortController();
    totals(initial.signal).then(setSummary).catch(e => {
      if (!initial.signal.aborted) setError(e.message);
    });
    return () => { initial.abort(); controller.current?.abort(); };
  }, []);

  async function start(apply) {
    if (busy || !file || (apply && !(confirmed && validated))) return;
    setBusy(apply ? "bulk" : "scan");
    setError("");
    setProgress(null);
    if (!apply) validate(null);
    controller.current = new AbortController();
    const body = new FormData();
    body.append("file", file);
    body.append("apply", String(apply));
    body.append("confirmed", String(confirmed));
    try {
      const res = await fetch(url, { method: "POST", body, signal: controller.current.signal });
      if (!res.ok) throw new Error((await res.json()).detail || "Upload failed.");
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let pending = "";
      let last;
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const lines = (pending + value).split("\n");
        pending = lines.pop();
        for (const line of lines) {
          last = JSON.parse(line);
          if (last.error) throw new Error(last.error);
          setProgress({ ...last, apply });
        }
      }
      if (!last?.complete) throw new Error("Connection interrupted.");
      if (!apply) validate(last);
    } catch (e) {
      setError((e.name === "AbortError" ? "Stopped." : e.message) +
        (apply ? " Retry the same file to resume from committed batches." : ""));
    } finally {
      setBusy("");
      totals().then(setSummary).catch(() => setSummary(null));
    }
  }

  return <section className="dm-card">
    <h2>Simulated workshop data</h2>
    <p className="dm-description">Upload one subject CSV or a regional ZIP with nested subject folders.
      Use the 39-column feedback format. Simulations stay separate from READ reports.</p>
    {summary && <div className="dm-stat-grid">
      {Object.entries(summary).map(([label, n]) => <div key={label} className="dm-stat">
        <strong>{count(n)}</strong> {label}
      </div>)}
    </div>}
    <input type="file" accept=".zip,.csv" aria-label="Simulated ZIP or CSV" style={{ maxWidth: "100%" }}
      disabled={Boolean(busy)} onChange={e => {
        select(e.target.files[0] || null); validate(null); confirm(false); setProgress(null); setError("");
      }} />
    <p className="dm-description">128 MiB maximum. Validation checks format and values. Import checks
      database conflicts. Each completed batch stays saved if a later batch fails.</p>
    <label className="dm-authorization">
      <input type="checkbox" checked={confirmed} disabled={Boolean(busy)} onChange={e => confirm(e.target.checked)} />
      I confirm these are simulated records and I am authorized to store them.
    </label>
    <div className="dm-actions">
      <button type="button" className="dm-btn dm-btn-secondary" disabled={!file || Boolean(busy)}
        onClick={() => start(false)}>Validate file</button>
      <button type="button" className="dm-btn dm-btn-primary" disabled={!validated || !confirmed || Boolean(busy)}
        onClick={() => start(true)}>Import or resume</button>
      {active && <button type="button" className="dm-btn dm-btn-secondary"
        onClick={() => controller.current?.abort()}>Stop</button>}
    </div>
    {active && <progress aria-label="Files processed" max={validated?.files || 1}
      value={busy === "bulk" ? progress?.files || 0 : undefined} style={{ width: "100%" }} />}
    <div role="status">
      {active && (busy === "bulk" ? "Importing… " : "Validating… ")}
      {progress && <p className="dm-description">
        {progress.complete && (progress.apply ? "Import complete. " : "Validation complete. ")}
        {count(progress.files)} feedback files · {count(progress.rows)} rows · {count(progress.reference)} reference files skipped.
        {progress.apply ? " Added " + count(progress.added) + " · Already stored " + count(progress.skipped)
          : " Previously imported by file hash " + count(progress.skipped) + " rows."}
      </p>}
    </div>
    {error && <p role="alert" className="dm-message dm-error">{error}</p>}
  </section>;
}
