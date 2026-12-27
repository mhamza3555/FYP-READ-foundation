import { useEffect, useState } from "react";
import Sidebar from "../components/Sidebar";
import Navbar from "../components/Navbar";
import { exportCsv } from "../report";
import "../styles/TrainerMatches.css";

export default function Feedback() {
  const [report, setReport] = useState(null);
  const [comments, setComments] = useState(null);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState({page:1, search:"", sentiment:""});
  useEffect(() => {
    const controller = new AbortController();
    const get = async suffix => {
      const r = await fetch("/api/read-foundation/feedback"+suffix, {signal:controller.signal});
      if (!r.ok) throw Error("Unable to load AJK feedback.");
      return r.json();
    };
    const fail = e => { if (!controller.signal.aborted) setError(e.message); };
    if (!report) Promise.all([get(""),get("/themes")]).then(([stats, themes]) =>
      setReport({...stats, themes:themes.theme_summaries})).catch(fail);
    const timer = setTimeout(() => get("/sentiment?"+new URLSearchParams(filter)).then(setComments).catch(fail),200);
    return () => {clearTimeout(timer); controller.abort();};
  }, [filter, report]);
  function change(values) {
    setComments(null);
    setError("");
    setFilter({...filter,page:1,...values});
  }
  return <div className="dashboard"><Sidebar/><div className="dashboard-content"><Navbar/>
    <main className="trainer-match" style={{padding:24}}>
      <h1>Workshop feedback</h1>
      <p>One evaluation per teacher and trainer in a workshop. Sentiment and themes come from the archive or uploaded workbooks.</p>
      {error && <p role="alert">{error}</p>}
      {report && <>
        <fieldset>
          <div className="finder-row"><h2>{report.total_responses.toLocaleString()} evaluations · {report.average_rating}/5</h2>
          <button className="primary-btn" onClick={()=>exportCsv("AJK-simulated-feedback",[
            ["Rating","Responses"],...Object.entries(report.ratings),[],["Sentiment","Responses"],
            ...Object.entries(report.sentiments),[],["Theme","Mentions"],...report.themes.map(t=>[t.theme,t.comment_count])
          ])}>Export summary CSV</button></div>
          <dl>{Object.entries(report.sentiments).map(([k,n])=><div key={k}><dt>{k}</dt>
            <dd>{n.toLocaleString()} · {(100*n/report.total_responses).toFixed(1)}%</dd></div>)}</dl>
          <details><summary>Ratings and themes</summary>
            {Object.entries(report.ratings).map(([k,n])=><p key={k}>{k}/5 · {n.toLocaleString()} ratings</p>)}
            {report.themes.map(t=><p key={t.theme}>{t.theme} · {t.comment_count.toLocaleString()} evaluations</p>)}
          </details>
        </fieldset>
        <div className="finder-row"><h2>Comments</h2>
          <input type="search" aria-label="Search feedback" style={{padding:12,borderRadius:10,border:"1px solid var(--edge)"}}
            placeholder="Search feedback" maxLength={100} value={filter.search} onChange={e=>change({search:e.target.value})}/>
          <label>Sentiment<select value={filter.sentiment} onChange={e=>change({sentiment:e.target.value})}>
            <option value="">All sentiments</option>{Object.keys(report.sentiments).map(k=><option key={k}>{k}</option>)}
          </select></label>
        </div>
      </>}
      {!comments && !error && <p role="status">Loading feedback…</p>}
      {comments && <>
        <div className="finder-row"><button disabled={filter.page===1} onClick={()=>change({page:filter.page-1})}>Previous</button>
        <span>{comments.total.toLocaleString()} results · Page {filter.page}</span>
        <button disabled={filter.page*10>=comments.total} onClick={()=>change({page:filter.page+1})}>Next</button></div>
        <ol>{comments.comments.map((c,i)=><li key={i}>
          <strong>{c.rating}/5 · {c.sentiment}</strong><p>{c.comment}</p>
          <p>Strength · {c.strength} — Improvement · {c.improvement}</p></li>)}</ol>
      </>}
    </main>
  </div></div>;
}
