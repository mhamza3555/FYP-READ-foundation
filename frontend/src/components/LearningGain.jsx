import { useEffect, useState } from "react";
import { FiInfo } from "react-icons/fi";
import { exportCsv } from "../report";
import "../styles/LearningGain.css";

const format = (value) => Number(value).toFixed(2);
const signed = (value) => (value > 0 ? "+" : "") + format(value);
const outcome = (row) => row.points > 0 ? "Improved" : row.points < 0 ? "Decreased" : "Unchanged";
const pageSize = 10;

function GroupResults({ rows, view }) {
  const trainers = view === "Trainers";
  const sessions = view === "Sessions";
  return (
    <table>
      <thead>
        <tr>
          <th>{trainers ? "Trainer" : sessions ? "Session" : "Participant region"}</th>
          {sessions && <th>Trainers</th>}
          {trainers && <th>Sessions</th>}
          <th>Assessments</th><th>Pre</th><th>Post</th>
          <th>Mean gain</th><th>Improved</th><th>Unchanged</th><th>Decreased</th>
          {(sessions || trainers) && <th>Comparison</th>}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id ?? row.name}>
            <th scope="row">
              {sessions && row.topic ? <span>{row.display_id} · {row.topic} workshop</span> : row.name}
              {trainers && <small>{row.display_id ?? row.id}</small>}
              {sessions && <small>{[row.district, row.date].filter(Boolean).join(" · ")}</small>}
            </th>
            {sessions && <td>{row.trainers.join(", ")}</td>}
            {trainers && <td>{row.sessions} <small>{row.eligible} eligible</small></td>}
            <td>{row.count}</td><td>{format(row.pre)}%</td><td>{format(row.post)}%</td>
            <td className={row.gain < 0 ? "lg-fall" : "lg-gain"}>{signed(row.gain)} pp</td>
            <td>{row.improved}</td><td>{row.unchanged}</td><td>{row.decreased}</td>
            {(sessions || trainers) && <td>{row.result}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function AssessmentResults({ rows }) {
  return (
    <table>
      <thead>
        <tr>
          <th>Participant / record</th><th>District</th><th>Session</th>
          <th>Pre</th><th>Post</th><th>Maximum</th><th>Points gained</th>
          <th>Gain</th><th>Outcome</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.reference}>
            <th scope="row">{row.participant || row.reference}</th>
            <td>{row.district}</td><td>{row.display_id ?? row.session ?? "Awaiting register"}</td>
            <td>{row.pre}</td><td>{row.post}</td><td>{row.max}</td>
            <td>{signed(row.points)}</td>
            <td className={row.points < 0 ? "lg-fall" : "lg-gain"}>{signed(row.gain)} pp</td>
            <td>{outcome(row)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Results({ report, view }) {
  const [page, setPage] = useState(0);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const individual = view === "Participants";
  const [batch, setBatch] = useState(null);
  const request = new URLSearchParams({page, search: query, status}).toString();
  useEffect(() => {
    if (!individual) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const res = await fetch("/api/read-foundation/learning-gain/participants?" + request,
          {signal: controller.signal, cache:"no-store"});
        if (!res.ok) throw Error();
        const data = await res.json();
        if (!controller.signal.aborted) setBatch({...data, request});
      } catch {
        if (!controller.signal.aborted) setBatch({request, error:true, rows:[], total:0});
      }
    }, 200);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [individual, request]);
  const loading = individual && batch?.request !== request;
  const source = individual ? (batch?.rows ?? []) : report[view.toLowerCase()];
  if (!individual && !source.length) {
    return (
      <p className="lg-note">
        {view} will appear once administrators confirm session links in Dataset Management.
        {" "}{report.overall.count} assessment records are available for regional analysis.
      </p>
    );
  }
  const needle = query.trim().toLowerCase();
  const rows = individual ? source : source.filter((row) => {
    if (status && outcome(row) !== status) return false;
    return [row.display_id, row.name, view === "Sessions" && row.topic ? row.topic + " workshop" : "", row.id, row.district, row.reference, row.participant, row.session,
      row.topic, row.region, row.date, row.result, row.trainers?.join(" ")]
      .some((value) => String(value ?? "").toLowerCase().includes(needle));
  });
  const start = page * pageSize;
  const visible = individual ? rows : rows.slice(start, start + pageSize);
  const total = individual ? batch?.total ?? 0 : rows.length;
  const { rules } = report;

  return (
    <>
      {individual && <p>Each row is one assessment. Unlinked records use a batch and district reference.</p>}
      {view !== "Regions" && !individual && (
        <p>
          The linked average is {signed(report.benchmark)} pp. Sessions with at least {rules.min_group} scores
          are compared with that average. A consistent trainer result requires at least {rules.min_sessions} eligible
          sessions and {rules.consistency_pct}% on the same side of the average.
          {" "}
          <button type="button" className="lg-help" popoverTarget="shared-gain"
            aria-label="How shared workshops affect learning gain">
            <FiInfo aria-hidden="true" />
          </button>
          <span id="shared-gain" popover="auto">
            Each co-trainer gets the same workshop learning gain. The overall average counts
            each assessment once. Feedback ratings are individual to each trainer.
          </span>
        </p>
      )}
      <div className="lg-controls">
        {!individual && rows.length > 0 && (
          <button onClick={() => exportCsv(view, [
            ["Display ID", view, "Assessments", "Pre (%)", "Post (%)", "Gain (pp)", "Improved", "Unchanged", "Decreased", "Comparison"],
            ...rows.map(r => [r.display_id ?? "", r.name, r.count, r.pre, r.post, r.gain, r.improved, r.unchanged, r.decreased, r.result]),
          ])}>Export CSV</button>
        )}
        <input type="search" aria-label={"Search " + view}
          placeholder={"Search " + view.toLowerCase()} value={query}
          onChange={(e) => { setQuery(e.target.value); setPage(0); }} />
        {individual && (
          <select aria-label="Assessment outcome" value={status}
            onChange={(e) => { setStatus(e.target.value); setPage(0); }}>
            <option value="">All outcomes</option>
            <option>Improved</option><option>Unchanged</option><option>Decreased</option>
          </select>
        )}
      </div>
      {loading ? <p role="status">Loading assessments…</p> : batch?.error ? <p role="alert">Could not load assessments.</p> : rows.length ? (
        <div className="lg-scroll">
          {individual ? <AssessmentResults rows={visible} /> : <GroupResults rows={visible} view={view} />}
        </div>
      ) : <p role="status">No matching results.</p>}
      {!loading && total > 0 && (
        <div className="lg-controls">
          <span aria-live="polite">{start + 1}–{start + visible.length} of {total}</span>
          {total > pageSize && (
            <>
              <button disabled={!page} onClick={() => setPage(page - 1)}>Previous</button>
              <button disabled={start + pageSize >= total} onClick={() => setPage(page + 1)}>Next</button>
            </>
          )}
        </div>
      )}
    </>
  );
}

export default function LearningGain() {
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  const [view, setView] = useState("Regions");
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch("/api/read-foundation/learning-gain/report", {
          credentials: "include", cache: "no-store", signal: controller.signal,
        });
        if (!response.ok) {
          throw new Error(response.status === 503
            ? "No eligible assessment records yet. Check the session register."
            : "Could not load learning gains. Check your login and refresh.");
        }
        const data = await response.json();
        if (!controller.signal.aborted) setReport(data);
      } catch (err) {
        if (!controller.signal.aborted) setError(err.message);
      }
    }
    load();
    return () => controller.abort();
  }, [refresh]);

  const views = ["Regions", "Sessions", "Trainers"];
  if (report?.can_view_participants) views.push("Participants");
  const low = report?.regions.at(-1);
  const review = report?.trainers.filter((row) => row.result === "Consistently below");

  return (
    <section className="lg-report" aria-label="Learning gain breakdown">
      <div className="lg-controls">
        <h2>Learning gain breakdown</h2>
        <button onClick={() => {
          setError(""); setReport(null); setView("Regions"); setRefresh(refresh + 1);
        }}>Refresh</button>
      </div>
      {error && <p role="alert">{error}</p>}
      {!report && !error && <p role="status">Loading assessment results…</p>}
      {report && (
        <>
          <p>
            {report.linked} of {report.overall.count} assessments linked to verified sessions.
            {" "}Gain in percentage points (pp) compares scores across different test maximums.
          </p>
          <div className="lg-controls">
            {views.map((name) => (
              <button key={name} aria-pressed={view === name} onClick={() => setView(name)}>{name}</button>
            ))}
          </div>
          <Results key={view} view={view} report={report} />
          {view === "Regions" && low && low.gain < report.overall.gain && (
            <p className="lg-note">
              Review {low.name} first. Its average gain was {signed(low.gain)} pp
              across {low.count} assessments, compared with {signed(report.overall.gain)} pp overall.
              {" "}{low.decreased + low.unchanged} scores stayed flat or declined.
            </p>
          )}
          {view === "Trainers" && review.length > 0 && (
            <p className="lg-note">
              Review session topics, starting scores and attendance for {review.map((r) => r.name).join(", ")}
              {" "}before planning coaching.
            </p>
          )}
        </>
      )}
    </section>
  );
}
