import { useEffect, useState } from "react";
import { FiUploadCloud, FiDownload } from "react-icons/fi";
import "../styles/Imports.css";
import Navbar from "../components/Navbar";
import Sidebar from "../components/Sidebar";
import "../styles/TrainerMatches.css";

function Coverage({ data }) {
  const [group, setGroup] = useState("district");
  const [metric, setMetric] = useState("workshops");
  const rows = [...data[group]].sort((a,b)=>b[metric]-a[metric] || a.label.localeCompare(b.label));
  const max = rows[0]?.[metric] || 1;
  return <section className="coverage">
    <div className="finder-row">
      <h3>{metric==="visits"?"Participant visits":"Workshops"} by {group}</h3>
      <div className="coverage-options">
        <select aria-label="Group by" value={group} onChange={e=>setGroup(e.target.value)}>
          <option value="district">District</option><option value="subject">Subject</option>
        </select>
        <select aria-label="Measure" value={metric} onChange={e=>setMetric(e.target.value)}>
          <option value="workshops">Workshops</option><option value="visits">Participant visits</option>
        </select>
      </div>
    </div>
    <ol>{rows.map(row=><li key={row.label}>
      <span>{row.label}</span><div aria-hidden="true"><i style={{width:100*row[metric]/max+"%"}}/></div>
      <b>{row[metric].toLocaleString("en-US")}</b>
    </li>)}</ol>
  </section>;
}

function ImportSample({ rows }) {
  if (!rows?.length) return null;
  const profiles = "name" in rows[0];
  const columns = profiles ? ["Trainer", "Subject", "District", "Sessions", "Rating"]
    : ["Subject", "District", "Trainer", "Start date", "Participants", "Avg. gain"];
  return <div className="workshop-preview" tabIndex={0} role="region" aria-label="Import sample">
    <table>
      <thead><tr>{columns.map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead>
      <tbody>{rows.map((row, i) => <tr key={i}>
        {profiles ? <>
          <th scope="row">{row.name}</th><td>{row.subject}</td><td>{row.district}</td>
          <td>{row.sessions}</td><td>{row.rating}/5</td>
        </> : <>
          <th scope="row">{row.subject}</th><td>{row.district}</td><td>{row.trainers}</td>
          <td>{row.day}</td><td>{row.participants}</td><td>{row.gain>0?"+":""}{row.gain} pp</td>
        </>}
      </tr>)}</tbody>
    </table>
  </div>;
}

export default function DatasetManagement() {
  const [history,setHistory] = useState([]);
  const [data,setData] = useState(null);
  const [error,setError] = useState("");
  const [file,setFile] = useState(null);
  const [result,setResult] = useState(null);
  const [busy,setBusy] = useState(false);
  const [reload,setReload] = useState(0);
  useEffect(()=>{
    const controller = new AbortController();
    fetch("/api/ajk/excel/history",{signal:controller.signal,cache:"no-store"})
      .then(r=>r.ok?r.json():[]).then(setHistory).catch(()=>{});
    fetch("/api/ajk/source",{signal:controller.signal,cache:"no-store"})
      .then(r=>{if (!r.ok) throw Error();return r.json();})
      .then(setData).catch(()=>{if(!controller.signal.aborted) setError("Unable to read dataset totals.");});
    return ()=>controller.abort();
  },[reload]);
  async function upload(event) {
    event.preventDefault();
    if (!file) {
      setError("Choose an Excel or CSV file.");
      return;
    }
    const form = new FormData();
    form.append("file",file);
    form.append("kind","operational");
    if (result) form.append("confirm",result.digest);
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/ajk/excel",{method:"POST",body:form});
      if (response.status===401) throw Error("Session expired. Sign in again.");
      if (response.status>=500) throw Error("Import service unavailable. Check the server and try again.");
      const json = await response.json();
      if (!response.ok) throw Error(typeof json.detail==="string"?json.detail:"Check the workbook and try again.");
      setResult(json);
      if(json.saved) {
        setData(null);
        setReload(n=>n+1);
      }
    } catch(e) {
      setError(e.message);
      setResult(null);
    } finally {setBusy(false);}
  }
  return <div className="dashboard"><Sidebar/><div className="dashboard-content"><Navbar/>
    <main className="trainer-match" style={{padding:24}}>
      <h1>Dataset management</h1>
      <form noValidate onSubmit={upload} className="import-card">
        <fieldset disabled={busy}>
          <div className="finder-row">
            <h2>Import data</h2>
            <div className="template-links"><FiDownload /> Templates
              <a href="/api/ajk/excel/template.csv?trainers=true" download="Trainers.csv">Trainers</a>
              <a href="/api/ajk/excel/template" download>Workshops</a>
            </div>
          </div>
          <label className="file-box">
            <FiUploadCloud size={28}/>
            <strong>{file?.name || "Choose a file or drop it here"}</strong>
            <small>Excel or CSV · 5 MB · 10,000 rows</small>
            <input type="file" aria-label="Upload data" accept=".xlsx,.xls,.csv" onChange={e=>{
              setFile(e.target.files[0] || null);setResult(null);setError("");
            }} />
          </label>
          <div className="finder-row">
            {!result?.saved && <button className="primary-btn" type="submit">
              {busy?"Processing…":result?"Confirm import":"Preview file"}
            </button>}
            {result?.saved && <button type="reset" onClick={()=>{
              setFile(null);setResult(null);setError("");
            }}>Upload another file</button>}
          </div>
          {error && <p role="alert">{error}</p>}
          {result && <div role="status">
            <strong>{result.saved?"Import complete":"Preview · no changes saved"}</strong>
            <dl>{Object.entries(result.summary).map(([key,value])=><div key={key}><dt>{key.replaceAll("_"," ")}</dt><dd>{value}</dd></div>)}</dl>
            <ImportSample rows={result.preview}/>
            {result.summary.reused_ids>0 && <p>Reused IDs receive separate trainer codes. Existing profiles stay unchanged.</p>}
            {result.summary.workshops>0 && <p>Retrain forecasts after importing workshops.</p>}
          </div>}
        </fieldset>
      </form>
      <fieldset className="dataset-overview">
        <div className="finder-row">
          <h2>Dataset overview</h2>
          {data && <p>{data.first_day} – {data.last_day}</p>}
        </div>
        {data ? <>
          <dl>{["workshops","teachers","trainers","districts","subjects","visits","evaluations"].map(key =>
            <div key={key}><dt>{key}</dt><dd>{data[key].toLocaleString()}</dd></div>)}</dl>
          {data.coverage && <Coverage data={data.coverage}/>}
          {data.preview?.length > 0 && <>
            <h3>Recent workshops by subject</h3>
            <ImportSample rows={data.preview}/>
          </>}
        </> : !error && <p role="status">Checking source…</p>}
      </fieldset>
      {history.length>0 && <fieldset><h2>Recent imports</h2>
        {history.map(batch=><details key={batch.imported_at}><summary>{new Date(batch.imported_at).toLocaleString()} · {batch.trainers ? batch.trainers+" trainers" : batch.workshops+" workshops · "+batch.evaluations+" evaluations"}</summary><ImportSample rows={batch.preview}/></details>)}
      </fieldset>}
    </main>
  </div></div>;
}
