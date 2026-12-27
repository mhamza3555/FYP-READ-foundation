import { useEffect, useState } from "react";
import "../styles/TrainerMatches.css";

const endpoint = "/api/trainers/recommendations";

export default function TrainerMatches() {
  const [options, setOptions] = useState(null);
  const [region, setRegion] = useState("");
  const [results, setResults] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    fetch(endpoint, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw Error();
      setOptions(await response.json());
    }).catch(() => {
      if (!controller.signal.aborted) setError("Could not load READ profiles. Refresh to retry.");
    });
    return () => controller.abort();
  }, []);

  async function find(event) {
    event.preventDefault();
    const input = Object.fromEntries(new FormData(event.currentTarget));
    if (!input.planned_date) delete input.planned_date;
    setBusy(true);
    setResults(null);
    setError("");
    try {
      const response = await fetch(endpoint, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input),
      });
      const data = await response.json();
      if (!response.ok) throw Error(typeof data.detail === "string" ? data.detail : "Check your requirements.");
      setResults(data);
    } catch (e) {
      setError(e.message || "Could not retrieve matches.");
    } finally {
      setBusy(false);
    }
  }

  const criteria = results?.criteria;
  return <section className="trainer-match">
    <h1>Find a trainer</h1>
    <p>Compare up to five READ trainers by subject expertise and past performance. Location is a preference. Confirm availability directly.</p>
    {error && <p role="alert">{error}</p>}
    {!options && !error && <p role="status">Loading subjects…</p>}
    {options && (options.subjects.length === 0 ? <p>No trainer subjects available.</p> :
      <form onSubmit={find} onChange={() => { setResults(null); setError(""); }}>
        <fieldset disabled={busy}>
          <label>Subject<select name="subject" required defaultValue="">
            <option value="" disabled>Choose subject</option>
            {options.subjects.map(s => <option key={s}>{s}</option>)}
          </select></label>
          <label>Preferred region<select name="region" value={region} onChange={e => setRegion(e.target.value)}>
            <option value="">All regions</option>
            {[...new Set(options.locations.map(l => l.region))].map(r => <option key={r}>{r}</option>)}
          </select></label>
          <label>District<select name="district" key={region} disabled={!region}>
            <option value="">Any district</option>
            {options.locations.filter(l => l.region === region).map(l =>
              <option key={l.district}>{l.district}</option>)}
          </select></label>
          <label>Priority<select name="priority">
            {options.priorities.map(p => <option key={p}>{p}</option>)}
          </select></label>
          <label>Planned date (optional)<input type="date" name="planned_date" /></label>
          <button className="primary-btn" disabled={busy}>{busy ? "Matching…" : "Find top 5"}</button>
        </fieldset>
      </form>)}
    {results && <>
      <h2 role="status">{criteria.subject} · Showing {results.matches.length} of {results.eligible} qualified trainers</h2>
      <p>{criteria.priority} priority · {criteria.district || criteria.region || "All locations"}
        {criteria.planned_date && " · " + criteria.planned_date + " (availability unverified)"}
        {results.excluded > 0 && " · " + results.excluded + " excluded for insufficient evidence"}</p>
      <details><summary>How we rank trainers</summary>
        <p>Primary expertise earns 40 points, secondary 30. Historical gain earns up to {results.weights.gain} points
          (0 to 30 percentage points, capped), feedback up to {results.weights.feedback} (out of 5),
          attendance up to {results.weights.attendance} (out of 100%).
          {criteria.region ? " Location earns 10 for a match, 5 for region only and 0 otherwise." : " Scores are scaled from 90 to 100 without location."}
          {" "}Ties favor more sessions, then trainer ID. These are advisory scores, not probabilities. Dates do not affect rank.</p>
      </details>
      <ol>{results.matches.map((t, i) => <li key={t.id}>
        <div className="match-title"><strong>#{i + 1}</strong><h3>{t.name}</h3><strong>{t.score} / 100</strong></div>
        <p>{t.id} · {t.district || "District unknown"}, {t.region || "Region unknown"} {t.location && " · " + t.location}</p>
        <p>{t.expertise} specialization in {criteria.subject}. Across {t.sessions} recorded sessions, this trainer averaged
          {" "}<b>{t.gain} pp</b> learning gain, <b>{t.rating}/5</b> feedback and <b>{t.attendance}%</b> attendance.</p>
        <div className="match-points">{Object.entries(t.points).map(([label, value]) =>
          <span key={label}>{label} +{value}</span>)}</div>
      </li>)}</ol>
    </>}
  </section>;
}
