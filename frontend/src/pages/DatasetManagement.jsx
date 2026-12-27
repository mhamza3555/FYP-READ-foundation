import { useEffect, useState } from "react";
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
    const form = new FormData();
    form.append("file",file);
    form.append("kind",kind);
    if (result) form.append("confirm",result.digest);
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/ajk/excel",{method:"POST",body:form});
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
      <form onSubmit={upload} onChange={()=>{setResult(null);setError("");}}>
        <fieldset disabled={busy}>
          <div className="finder-row">
            <h2>Import workshops</h2>
            <a style={{color:"var(--accent)"}} href="/api/ajk/excel/template" download>Download Excel template</a>
          </div>
          <p>Use one row per participant and trainer. Upload complete new AJK workshops only. Maximum 10,000 rows or 5 MB.</p>
          <details><summary>How to fill in the template</summary>
            <p>Use unique session IDs and participant IDs instead of names. Repeat the same participant ID, scores and attendance for each co-trainer. Use a trainer ID from Trainer Profiles only for that same person and subject.</p>
            <p>Use separate IDs for operational and simulated trainers. For new trainers, enter a new ID, name, qualification, years of experience and home district. Use YYYY-MM-DD or Excel dates, Present or Absent for each scheduled day (1–5), scores from 0 to 100 and a rating from 1 to 5. Leave unused days blank. Comments and labels are optional.</p>
            <p>Only submit authorized data. Saved rows contribute to the same reports as the simulated archive. Forecasts require retraining after an import.</p>
          </details>
          <div className="finder-fields" style={{gridTemplateColumns:"repeat(auto-fit,minmax(min(100%,260px),1fr))"}}>
            <label>Excel workbook (.xlsx)
              <input style={{display:"block",maxWidth:"100%",marginTop:20}} type="file" required accept=".xlsx" onChange={e=>setFile(e.target.files[0]||null)}/>
            </label>
            <label>Record source<select required value={kind} onChange={e=>setKind(e.target.value)}>
              <option value="">Choose source</option><option value="simulated">Simulated</option><option value="operational">Operational records</option>
            </select></label>
          </div>
          {error && <p role="alert">{error}</p>}
          {result && <div role="status">
            <strong>{result.saved?"Imported into PostgreSQL":"Preview · nothing saved yet"}</strong>
            <dl>{Object.entries(result.summary).map(([key,value])=><div key={key}><dt>{key.replaceAll("_"," ")}</dt><dd>{value}</dd></div>)}</dl>
          </div>}
          {!result?.saved && <button className="primary-btn" disabled={!file||!kind||busy}>
            {busy?"Processing…":result?"Import into database":"Preview workbook"}
          </button>}
        </fieldset>
      </form>
      <fieldset><h2>Active dataset</h2>
        <p>Base archive · AJK_All_14.zip</p>
        <p>Simulated workshops with generated attendance. Totals include successful Excel imports.</p>
        {data ? <dl>{Object.entries(data).map(([name,value])=><div key={name}>
          <dt>{name.replaceAll("_"," ").toUpperCase()}</dt><dd>{value.toLocaleString()}</dd>
        </div>)}</dl> : !error && <p role="status">Checking source…</p>}
        <p>Each visit represents one teacher at a workshop. A visit can include evaluations for multiple trainers.</p>
      </fieldset>
      {history.length>0 && <fieldset><h2>Recent Excel imports</h2>
        {history.map(batch=><p key={batch.imported_at}>{new Date(batch.imported_at).toLocaleString()} · {batch.source_type} · {batch.workshops} workshops · {batch.evaluations} evaluations</p>)}
      </fieldset>}
    </main>
  </div></div>;
}
