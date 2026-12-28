import { useEffect, useState } from "react";
import { FiUploadCloud, FiDownload } from "react-icons/fi";
import "../styles/Imports.css";
import Navbar from "../components/Navbar";
import Sidebar from "../components/Sidebar";
import "../styles/TrainerMatches.css";

export default function DatasetManagement() {
  const [history,setHistory] = useState([]);
  const [data,setData] = useState(null);
  const [error,setError] = useState("");
  const [file,setFile] = useState(null);
  const [kind,setKind] = useState("");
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
    if (!file || !kind) {
      setError(!file ? "Choose an Excel or CSV file." : "Select a record source.");
      return;
    }
    const form = new FormData();
    form.append("file",file);
    form.append("kind",kind);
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
            <label>Record source<select value={kind} onChange={e=>{
              setKind(e.target.value);setResult(null);setError("");
            }}>
              <option value="">Choose source</option><option value="simulated">Test records</option>
              <option value="operational">Operational records</option>
            </select></label>
            {!result?.saved && <button className="primary-btn" type="submit">
              {busy?"Processing…":result?"Confirm import":"Preview file"}
            </button>}
            {result?.saved && <button type="reset" onClick={()=>{
              setFile(null);setResult(null);setError("");setKind("");
            }}>Upload another file</button>}
          </div>
          {error && <p role="alert">{error}</p>}
          {result && <div role="status">
            <strong>{result.saved?"Import complete":"Preview · no changes saved"}</strong>
            <dl>{Object.entries(result.summary).map(([key,value])=><div key={key}><dt>{key.replaceAll("_"," ")}</dt><dd>{value}</dd></div>)}</dl>
            {result.summary.reused_ids>0 && <p>Reused IDs receive separate trainer codes. Existing profiles stay unchanged.</p>}
            {result.summary.workshops>0 && <p>Retrain forecasts after importing workshops.</p>}
          </div>}
        </fieldset>
      </form>
      <fieldset><h2>Dataset overview</h2>
        {data ? <dl>{Object.entries(data).map(([name,value])=><div key={name}>
          <dt>{name.replaceAll("_"," ").toUpperCase()}</dt><dd>{value.toLocaleString()}</dd>
        </div>)}</dl> : !error && <p role="status">Checking source…</p>}

      </fieldset>
      {history.length>0 && <fieldset><h2>Recent imports</h2>
        {history.map(batch=><p key={batch.imported_at}>{new Date(batch.imported_at).toLocaleString()} · {batch.source_type === "operational" ? "Operational records" : "Test records"} · {batch.trainers ? batch.trainers+" trainers" : batch.workshops+" workshops · "+batch.evaluations+" evaluations"}</p>)}
      </fieldset>}
    </main>
  </div></div>;
}
