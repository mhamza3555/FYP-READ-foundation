import { useEffect, useState } from "react";
import { FiArrowRight, FiActivity } from "react-icons/fi";
import Sidebar from "../components/Sidebar";
import Navbar from "../components/Navbar";
import "../styles/GainDemo.css";

const endpoint = "/api/ml/gain";

async function request(options) {
  const res = await fetch(endpoint, { cache: "no-store", ...options });
  if (res.status === 401) throw Error("Your session expired. Sign in again.");
  if (!res.ok) throw Error(res.status === 422 ? "Check the subject and score." : "The model is unavailable. Please retry.");
  return res.json();
}

export default function GainDemo() {
  const [data, setData] = useState(null);
  const [index, setIndex] = useState(0);
  const [score, setScore] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const track = data?.tracks[index];
  const metrics = data?.metrics;
  useEffect(() => {
    const controller = new AbortController();
    request({signal:controller.signal}).then(setData).catch(e => {
      if (!controller.signal.aborted) setError(e.message);
    });
    return () => controller.abort();
  }, []);

  function reset() {
    setResult(null);
    setError("");
  }

  async function predict(event) {
    event.preventDefault();
    reset();
    setBusy(true);
    try {
      setResult(await request({
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({track:track.name, pre:Number(score)}),
        signal:AbortSignal.timeout(10000)
      }));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return <div className="dashboard">
    <Sidebar />
    <div className="dashboard-content">
      <Navbar />
      <main className="gain-lab">
        <header>
          <strong>RWANDA COHORT II · RESEARCH DEMO</strong>
          <h1>Learning gain prediction</h1>
          <p>Estimate how a teacher’s score might change after training. This model has no role in READ trainer selection.</p>
        </header>
        {error && <p role="alert">{error} {!data && <button onClick={() => window.location.reload()}>Reload</button>}</p>}
        {!data && !error && <p role="status">Loading model…</p>}
        {track && <>
          <div className="gain-grid">
            <form onSubmit={predict}>
              <h2>Training details</h2>
              <label>Subject and level
                <select disabled={busy} value={index} onChange={e => {
                  setIndex(Number(e.target.value)); setScore(""); reset();
                }}>
                  {data.tracks.map((t,i) => <option key={t.name} value={i}>{t.name}</option>)}
                </select>
              </label>
              <label>Pre-test score (%)
                <input type="number" required min={track.low} max={track.high} step="0.01"
                  aria-describedby="gain-range" placeholder="e.g. 60" disabled={busy} value={score}
                  onChange={e => {setScore(e.target.value); reset();}} />
              </label>
              <p id="gain-range">Observed range {track.low}–{track.high}% across {track.count} assessments</p>
              <button disabled={busy || score === ""} className="primary-btn">{busy ? "Estimating…" : "Predict gain"} <FiArrowRight /></button>
            </form>
            <section aria-live="polite">
              <h2>Estimated change</h2>
              {!result ? <div className="gain-empty"><FiActivity /><p>Choose a subject and enter a score to compare the pre-test and estimated post-test.</p></div> :
              <div className="gain-answer">
                <b>{result.gain > 0 ? "+" : ""}{result.gain.toFixed(2)}</b> percentage points
                {[["Pre-test", result.pre], ["Estimated post-test", result.post]].map(([label, value]) =>
                  <div key={label}>
                    <span>{label} <b>{value.toFixed(2)}%</b></span>
                    <div className="gain-meter"><div style={{width:value+"%"}} /></div>
                  </div>)}
                <p>Predictions on held-out Rwanda records missed the actual gain by {metrics.mae.toFixed(2)} points on average. Individual errors can be larger.</p>
              </div>}
            </section>
          </div>
          <section>
            <h2>How reliable is this estimate?</h2>
            <p>Ridge regression · {metrics.n} paired assessments · Five-fold validation within six subject groups</p>
            <div className="gain-stats">
              {[[metrics.mae, "Mean absolute error"],[metrics.baseline, "Baseline error"],[metrics.rmse, "Root mean squared error"],[metrics.r2,"Gain R²"]].map(([value,label]) =>
                <div key={label}><b>{value.toFixed(label === "Gain R²" ? 3 : 2)}</b>{label}</div>)}
            </div>
            <p>The model only narrowly beat using each subject’s average post-test score. On 300 READ records, a separate pre-test-only model had a larger error than the simple average (10.33 vs 7.97 points).</p>
            <a href="https://doi.org/10.17632/g36zrks68z.1" target="_blank" rel="noreferrer">View the Rwanda training study ↗</a>
          </section>
        </>}
      </main>
    </div>
  </div>;
}
