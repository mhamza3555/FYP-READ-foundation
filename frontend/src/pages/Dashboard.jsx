import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FiArrowRight, FiClipboard, FiDownload, FiFilter, FiRefreshCw, FiTrendingUp, FiUsers } from "react-icons/fi";
import { LuGraduationCap } from "react-icons/lu";
import Sidebar from "../components/Sidebar";
import Navbar from "../components/Navbar";
import { exportCsv } from "../report";
import "../styles/Dashboard.css";

const format = value => value.toLocaleString("en", { maximumFractionDigits: 2 });
const gain = n => (n > 0 ? "+" : "") + format(n) + " pp";
const blank = { region: "", district: "", trainer: "", start: "", end: "" };
const metrics = [
  ["Assessments", FiClipboard, row => format(row.count)],
  ["Average gain", FiTrendingUp, row => gain(row.gain)],
  ["Post-test score", LuGraduationCap, row => format(row.post) + "%"],
  ["Attendance", FiUsers, row => format(row.attendance) + "%"],
];

function Outcomes({ data }) {
  const [choice, select] = useState("Improved");
  const outcomes = ["Improved", "Unchanged", "Decreased"];
  const pct = name => data[name.toLowerCase()] * 100 / data.count;
  const end = pct("Improved") + pct("Unchanged");
  return <section className="sheet outcomes">
    <h2>Learning outcomes</h2>
    <div className="ring" style={{ "--first": pct("Improved") + "%", "--second": end + "%" }}>
      <div key={choice} aria-live="polite"><strong>{format(pct(choice))}%</strong>{choice}</div>
    </div>
    <div className="outcome-columns">
      <div className="outcome-head"><span>Outcome</span><span>Count</span><span>Share</span></div>
      {outcomes.map(name => <button key={name} aria-pressed={choice === name} onClick={() => select(name)}>
        <span><i className={name} />{name}</span>
        <span>{format(data[name.toLowerCase()])}</span>
        <span>{pct(name).toFixed(1)}%</span>
      </button>)}
    </div>
  </section>;
}

function Performance({ rows, onSelect }) {
  const [page, setPage] = useState(0);
  const size = 5;
  const pages = Math.ceil(rows.length / size);
  return <section className="sheet performance">
    <div className="overview-row">
      <h2>District performance</h2>
      {pages > 1 && <div className="plot-pages">
        <button aria-label="Previous districts" disabled={!page} onClick={() => setPage(page - 1)}>‹</button>
        <span aria-live="polite">{page + 1} / {pages}</span>
        <button aria-label="Next districts" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>›</button>
      </div>}
    </div>
    <div className="plot">
      <div className="axis">{[100, 80, 60, 40, 20, 0].map(y => <span key={y}>{y}%</span>)}</div>
      <div className="plot-scroll">
        {rows.slice(page * size, (page + 1) * size).map(row => <button key={JSON.stringify([row.region, row.district])}
          title={row.region + " · " + row.district + " · Pre " + row.pre + "% · Post " + row.post + "%"}
          aria-label={"Filter to " + row.district + ", " + row.region + ", pre " + row.pre + "%, post " + row.post + "%"}
          onClick={() => onSelect(row)}>
          <span className="bars">
            <i style={{ height: row.pre + "%" }} /><i style={{ height: row.post + "%" }} />
          </span>
          <span className="bar-name">{row.district}</span>
        </button>)}
      </div>
    </div>
    <div className="plot-key"><i className="Decreased" />Pre-test<i className="Improved" />Post-test</div>
  </section>;
}

function download(data, filters) {
  const columns = ["region", "district", "count", "pre", "post", "gain", "improved", "unchanged",
    "decreased", "attendance", "present", "absent", "linked"];
  exportCsv("training", [
    ["AJK · includes test records", "Training overview", new Date().toISOString()],
    ["Region", filters.region || "All", "District", filters.district || "All",
      "Trainer", data.trainers[filters.trainer] || "All", "From", filters.start, "To", filters.end],
    ["Region", "District", "Assessments", "Pre (%)", "Post (%)", "Gain (pp)", "Improved",
      "Unchanged", "Decreased", "Attendance (%)", "Present", "Absent", "Linked"],
    ...[...data.rows, { ...data.overall, district: "Total" }].map(row => columns.map(key => row[key])),
    [], ["Day", "Present", "Absent"],
    ...data.overall.days.map((day, i) => [i + 1, day.present, day.absent]),
  ]);
}

function Breakdown({ data, onSelect }) {
  const [sort, setSort] = useState(["district", 1]);
  const [key, direction] = sort;
  const rows = [...data.rows].sort((a, b) => direction * (typeof a[key] === "string"
    ? a[key].localeCompare(b[key]) : a[key] - b[key]));
  return <section className="sheet">
    <div className="overview-row"><h2>District breakdown</h2><Link to="/analytics">Analytics <FiArrowRight /></Link></div>
    <div className="grid-scroll">
      <table><thead><tr>
        {Object.entries({ district: "District", count: "Assessments", pre: "Pre-test", post: "Post-test",
          gain: "Avg. gain", attendance: "Attendance" }).map(([column, title]) =>
          <th key={column} aria-sort={key !== column ? "none" : direction === 1 ? "ascending" : "descending"}>
            <button onClick={() => setSort([column, key === column ? -direction : 1])}>
              {title}{key === column && (direction === 1 ? " ↑" : " ↓")}
            </button>
          </th>)}
      </tr></thead>
      <tbody>{rows.map(row => <tr key={JSON.stringify([row.region, row.district])}>
        <th scope="row"><button onClick={() => onSelect(row)}>{row.district}<small>{row.region}</small></button></th>
        <td>{format(row.count)}</td><td>{row.pre}%</td><td>{row.post}%</td>
        <td>{gain(row.gain)}</td><td>{row.attendance}%</td>
      </tr>)}</tbody></table>
    </div>
  </section>;
}

function Report({ data, filters, update }) {
  const total = data.overall;
  function focus(row) {
    update({ ...filters, region: row.region, district: row.district });
    window.scrollTo({ top: 0 });
  }
  return <>
    <div className="overview-stats">
      {metrics.map(([title, Icon, display]) => <section className="sheet" key={title}>
        <Icon /><div>{title}<strong>{display(total)}</strong></div>
      </section>)}
    </div>
    <div className="overview-charts">
      <Performance rows={data.rows} onSelect={focus} />
      <Outcomes data={total} />
    </div>
    <Breakdown data={data} onSelect={focus} />
    <section className="sheet">
      <h2>Attendance by day</h2>
      <div className="grid-scroll">
        <table><thead><tr><th>Training day</th><th>Present</th><th>Absent</th></tr></thead>
          <tbody>{total.days.map((day, i) => <tr key={i}>
            <th scope="row">Day {i + 1}</th><td>{day.present}</td><td>{day.absent}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <p>Attendance is calculated across scheduled days only. Workshops last three or five days.</p>
    </section>
    <section className="sheet">
      <h2>Reading these results</h2>
      <p>{format(total.improved)} of {format(total.count)} assessments improved. Mean scores went from {total.pre}% to {total.post}%.
        {" "}Gain is the average change in percentage points (pp), adjusted for each test maximum.</p>
      <p>{format(total.linked)} assessments have matched session links. Trainer and date filters use matched sessions only.</p>
    </section>
  </>;
}

export default function Dashboard() {
  const [filters, setFilters] = useState(blank);
  const [advanced, setAdvanced] = useState(false);
  const [exportsOpen, setExportsOpen] = useState(false);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [version, setVersion] = useState(0);
  const invalid = filters.end && filters.start > filters.end;
  const active = Object.values(filters).some(Boolean);
  const ready = !busy && !error && data?.overall;

  function update(next) {
    setError("");
    setBusy(true);
    setExportsOpen(false);
    setFilters(next);
    setVersion(v => v + 1);
  }

  useEffect(() => {
    if (invalid) return;
    const controller = new AbortController();
    const params = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
    async function load() {
      try {
        const response = await fetch("/api/read-foundation/dashboard?" + params, {
          signal: controller.signal, cache: "no-store",
        });
        if (!response.ok) throw new Error(response.status === 503 ? "No eligible records are available yet."
          : response.status === 401 ? "Session expired. Reload to sign in." : "Unable to load the training report.");
        const result = await response.json();
        if (!controller.signal.aborted) setData(result);
      } catch (err) {
        if (!controller.signal.aborted) setError(err.message);
      } finally {
        if (!controller.signal.aborted) setBusy(false);
      }
    }
    load();
    return () => controller.abort();
  }, [filters, invalid, version]);

  const change = key => event => update({ ...filters, ...(key === "region" ? { district: "" } : {}), [key]: event.target.value });
  const scope = [filters.region, filters.district, data?.trainers[filters.trainer], filters.start && "From " + filters.start,
    filters.end && "Through " + filters.end].filter(Boolean).join(" · ");

  return <div className="dashboard">
    <Sidebar />
    <div className="dashboard-content">
      <Navbar />
      <main className="overview">
        <div className="overview-row">
          <div><h1>Training overview</h1><p>{scope || "Learning outcomes and attendance"}</p></div>
          <div className="report-actions">
            <button className="icon-btn" title="Refresh report" aria-label="Refresh report" onClick={() => update(filters)}><FiRefreshCw /></button>
            <button className="icon-btn" title="More filters" aria-label="More filters" aria-expanded={advanced}
              onClick={() => setAdvanced(!advanced)}><FiFilter /></button>
            <select aria-label="District" value={filters.district} onChange={change("district")}>
              <option value="">All districts</option>
              {data?.districts.map(name => <option key={name}>{name}</option>)}
            </select>
            <div className="export-wrap" onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setExportsOpen(false); }}
              onKeyDown={e => { if (e.key === "Escape") setExportsOpen(false); }}>
              <button className="primary-btn" disabled={!ready} aria-expanded={exportsOpen}
                onClick={() => setExportsOpen(!exportsOpen)}><FiDownload />Export report</button>
              {exportsOpen && ready && <div className="nav-pop">
                <button onClick={() => { download(data, filters); setExportsOpen(false); }}>Download CSV</button>
                <button onClick={() => { setExportsOpen(false); window.print(); }}>Print / Save PDF</button>
              </div>}
            </div>
          </div>
        </div>
        {active && <button className="clear-filters" onClick={() => { setAdvanced(false); update(blank); }}>Clear filters</button>}
        {advanced && <section className="sheet filter-grid">
          <label>Region<select value={filters.region} onChange={change("region")}>
            <option value="">All regions</option>
            {data?.regions.map(name => <option key={name}>{name}</option>)}
          </select></label>
          <label>Trainer<select value={filters.trainer} onChange={change("trainer")}>
            <option value="">All trainers</option>
            {Object.entries(data?.trainers || {}).map(([id, name]) => <option key={id} value={id}>{name} · {data.trainer_labels?.[id] ?? id}</option>)}
          </select></label>
          <label>Start date<input type="date" value={filters.start} onChange={change("start")} /></label>
          <label>End date<input type="date" min={filters.start} value={filters.end} onChange={change("end")} /></label>
          <p>Trainer and date filters include only matched sessions. Dates refer to the session start.</p>
        </section>}
        {invalid ? <p role="alert">Choose an end date on or after the start date.</p>
          : error ? <p role="alert">{error} <button className="primary-btn" onClick={() => update(filters)}>Retry</button></p>
          : busy ? <p role="status">Loading training results…</p>
          : !ready ? <p role="status">No assessments match these filters.</p>
          : <Report data={data} filters={filters} update={update} />}
      </main>
    </div>
  </div>;
}
