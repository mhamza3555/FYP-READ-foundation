import { useEffect, useState } from "react";
import Sidebar from "../components/Sidebar";
import Navbar from "../components/Navbar";
import { exportCsv } from "../report";
import { FiStar, FiDownload } from "react-icons/fi";
import "../styles/Dashboard.css";
import "../styles/FeedbackOverview.css";

const count = n => n.toLocaleString("en-US");
const color = (label,i) => ({
  Positive:"var(--teal)", Negative:"#e07962", Neutral:"#90b8ce", "Neutral/Mixed":"#8684c6"
}[label] || "hsl(" + (i*137%360) + " 50% 55%)");

export default function Feedback() {
  const [expanded,setExpanded] = useState(false);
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
  const sentiments = Object.entries(report?.sentiments ?? {}).sort((a,b)=>b[1]-a[1]);
  const share = n => (100*n/(report?.total_responses || 1)).toFixed(1)+"%";
  return <div className="dashboard"><Sidebar/><div className="dashboard-content"><Navbar/>
    <main className="overview fb-page">
      <div className="overview-row">
        <h1>Workshop feedback</h1>
        {report && <div className="report-actions">
          <button className="primary-btn" onClick={()=>exportCsv("AJK-feedback",[
            ["Rating","Responses"],...Object.entries(report.ratings),[],["Sentiment","Responses"],
            ...Object.entries(report.sentiments),[],["Theme","Mentions"],...report.themes.map(t=>[t.theme,t.comment_count])
          ])}><FiDownload/> Export summary CSV</button>
        </div>}
      </div>
      {error && <p role="alert">{error}</p>}
      {report && <>
        <div className="fb-grid">
          <section className="sheet">
            <h2>Participant ratings</h2>
            <div className="fb-average"><FiStar/> <strong>{report.average_rating ?? "—"}</strong> / 5
              <span>{count(report.total_responses)} evaluations</span>
            </div>
            {[5,4,3,2,1].map(k=><div className="fb-bar" key={k}>
              <span>{k} {k===1?"star":"stars"}</span>
              <div><i style={{width:share(report.ratings[k]||0)}}/></div>
              <b>{count(report.ratings[k]||0)}</b>
            </div>)}
          </section>
          <section className="sheet">
            <h2>Sentiment</h2>
            <div className="fb-strip" aria-hidden="true">{sentiments.map(([label,n],i)=>
              <i key={label} style={{width:share(n),background:color(label,i)}}/>)}</div>
            <div className="fb-columns"><span>Label</span><span>Count</span><span>Share</span></div>
            {sentiments.map(([label,n],i)=><div className="fb-columns" key={label}>
              <span><i style={{background:color(label,i)}}/>{label}</span>
              <b>{count(n)}</b><span>{share(n)}</span>
            </div>)}
          </section>
        </div>
        <section className="sheet">
          <div className="overview-row"><h2>Most mentioned themes</h2>
            {report.themes.length>6 && <button aria-expanded={expanded} onClick={()=>setExpanded(!expanded)}>
              {expanded?"Show fewer":"View all "+report.themes.length+" themes"}</button>}
          </div>
          <div className="fb-themes">{report.themes.slice(0,expanded?undefined:6).map(t=>
            <div key={t.theme}><span>{t.theme}</span><b>{count(t.comment_count)}</b></div>)}</div>
          {!report.themes.length && <p>No themes recorded.</p>}
        </section>
        <section className="sheet">
          <div className="overview-row"><h2>Comments</h2>
            <div className="report-actions">
              <input type="search" aria-label="Search feedback" placeholder="Search feedback"
                value={filter.search} onChange={e=>change({search:e.target.value})}/>
              <select aria-label="Sentiment" value={filter.sentiment} onChange={e=>change({sentiment:e.target.value})}>
                <option value="">All sentiments</option>{sentiments.map(([k])=><option key={k}>{k}</option>)}
              </select>
            </div>
          </div>
          {comments && <>
            <p role="status">{count(comments.total)} results</p>
            {!comments.total && <p>Try another search or sentiment.</p>}
            {comments.comments.map((c,i)=><article key={i}>
              <div className="fb-label"><FiStar/> {c.rating}/5 <strong>{c.sentiment}</strong></div>
              <p>{c.comment || "No written comment"}</p>
              <div className="fb-tags">
                {c.strength && <span><b>Strength</b> {c.strength}</span>}
                {c.improvement && <span><b>To improve</b> {c.improvement}</span>}
              </div>
            </article>)}
            {comments.total>10 && <div className="overview-row fb-nav">
              <button disabled={filter.page===1} onClick={()=>change({page:filter.page-1})}>Previous</button>
              Page {filter.page} of {count(Math.ceil(comments.total/10))}
              <button disabled={filter.page*10>=comments.total} onClick={()=>change({page:filter.page+1})}>Next</button>
            </div>}
          </>}
        </section>
      </>}
      {!comments && !error && <p role="status">Loading feedback…</p>}
    </main>
  </div></div>;
}
