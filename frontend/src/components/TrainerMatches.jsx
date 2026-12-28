import { FiUsers, FiUserCheck, FiUser, FiRefreshCcw, FiBookOpen, FiMap, FiMapPin, FiInfo, FiSearch } from "react-icons/fi";
import { useEffect, useState } from "react";
import "../styles/TrainerMatches.css";

const endpoint = "/api/trainers/recommendations";

export default function TrainerMatches() {
  const [options, setOptions] = useState(null);
  const [region, setRegion] = useState("");
  const [results, setResults] = useState(null);
  const [predict, setPredict] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    fetch(endpoint, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw Error();
      setOptions(await response.json());
    }).catch(() => {
      if (!controller.signal.aborted) setError("Could not load AJK profiles. Refresh to retry.");
    });
    return () => controller.abort();
  }, []);

  async function find(event) {
    event.preventDefault();
    const input = Object.fromEntries(new FormData(event.currentTarget));
    setPredict(false);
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
return <main className="trainer-match">
    <header className="finder-banner">
      <div>
        <span className="finder-kicker"><FiUsers /> Trainer recommendations</span>
        <h1>Find a trainer</h1>
        <p>Compare the top five AJK subject specialists by expertise, location and past performance.</p>
      </div>
      <div className="finder-orbit" aria-hidden="true">
        <FiUserCheck /><FiUser /><FiUser />
      </div>
    </header>
    {error && <p role="alert">{error}</p>}
    {!options && !error && <p role="status">Loading subjects…</p>}
    {options && (options.subjects.length === 0 ? <p>No trainer subjects available.</p> :
      <form onSubmit={find} onReset={() => { setRegion(""); setResults(null); setError(""); }}
        onChange={() => { setResults(null); setError(""); }}>
        <fieldset disabled={busy}>
          <div className="finder-row">
            <h2>Training needs</h2>
            <button type="reset"><FiRefreshCcw /> Reset</button>
          </div>
          <div className="finder-fields">
            <label><span><FiBookOpen /> Subject <b aria-hidden="true">*</b></span>
              <select name="subject" required defaultValue="">
                <option value="" disabled>Choose a subject</option>
                {options.subjects.map(s => <option key={s}>{s}</option>)}
              </select>
            </label>
            <label><span><FiMap /> Region</span>
              <select name="region" value={region} onChange={e => setRegion(e.target.value)}>
                <option value="">All regions</option>
                {[...new Set(options.locations.map(l => l.region))].map(r => <option key={r}>{r}</option>)}
              </select>
            </label>
            <label><span><FiMapPin /> District</span>
              <select name="district" key={region} disabled={!region}>
                <option value="">{region ? "All districts" : "Select a region first"}</option>
                {options.locations.filter(l => l.region === region).map(l =>
                  <option key={l.district}>{l.district}</option>)}
              </select>
            </label>
          </div>
          <div className="finder-row finder-actions">
            <p><FiInfo /> Nearby trainers get a bonus. Other locations can still appear.</p>
            <button className="primary-btn"><FiSearch />{busy ? "Finding matches…" : "Find top 5"}</button>
          </div>
        </fieldset>
      </form>)}
    {results && <section className="finder-results">
      <div className="finder-row">
        <h2 role="status">{criteria.subject} · Top {predict ? results.predicted.length : results.matches.length} of {results.eligible}</h2>
        <span>{criteria.district || criteria.region || "All locations"}</span>
      </div>
      {results.excluded > 0 && <p>{results.excluded} excluded for insufficient evidence.</p>}
      {results.model ? <>
        <div className="forecast-toggle" role="group" aria-label="Rank trainers by">
          <button aria-pressed={!predict} onClick={() => setPredict(false)}>Best match</button>
          <button aria-pressed={predict} onClick={() => setPredict(true)}>Predicted feedback</button>
        </div>
        <p role="status">{predict
          ? "Only trainers with forecasts are ranked here. Location does not affect this order."
          : "Best match uses historical performance and your location preference."}</p>
        <p>{results.model} estimates use previous ratings, learning gains, attendance and session counts. Includes test records.</p>
      </> : <p>Forecasts unavailable. Showing historical matches.</p>}
      {!predict && <details><summary>How we rank trainers</summary>
        <p>Subject specialists earn 40 points. Gain earns up to 20 points for 30 percentage points of improvement, feedback up to 20 for a 5/5 rating and attendance up to 10 for 100%.
          {criteria.region ? " Location earns 10 for a match, 5 for region only and 0 otherwise." : " Without a location preference, scores are scaled from 90 to 100."}
          {" "}Ties favor more sessions, then trainer ID. Confirm availability directly.</p>
      </details>}
      <ol>{(predict ? results.predicted : results.matches).map((t, i) => <li key={t.id}>
        <div className="finder-row">
          <div className="finder-person">
            <strong>#{i + 1}</strong>
            <div><h3>{t.name}</h3><p>{t.display_id ?? t.id} · {[t.district,t.region].filter(Boolean).join(", ") || "Location unknown"}</p></div>
          </div>
          <div className="finder-score">{predict
              ? <><b>{t.forecast.toFixed(2)}</b> / 5 <span>Predicted feedback</span></>
              : <><b>{t.score}</b> / 100 <span>Match score</span></>}</div>
        </div>
        <p className="finder-reason">{t.expertise} specialization in {criteria.subject}{t.location && " · " + t.location}</p>
        {!predict && Number.isFinite(t.forecast) && <p>Predicted next rating · <b>{t.forecast.toFixed(2)}/5</b></p>}
        <dl>{[["Past feedback",t.rating+"/5"],["Learning gain",t.gain+" pp"],["Attendance",t.attendance+"%"],["Sessions",t.sessions]].map(([key,value]) =>
          <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
        <details><summary>Match score breakdown · {t.score}/100</summary>
          <div className="match-points">{Object.entries(t.points).map(([label, value]) =>
            <span key={label}>{label} +{value}</span>)}</div>
        </details>
      </li>)}</ol>
    </section>}
  </main>;
}

