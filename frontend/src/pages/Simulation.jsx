import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import Sidebar from "../components/Sidebar";
import Navbar from "../components/Navbar";
import "../styles/Dashboard.css";
import "../styles/Simulation.css";

const tabs = ["Analytics", "Trainer profiles", "Training sessions", "Recommendations"];
const unique = values => [...new Set(values)].sort();
const number = n => n.toLocaleString("en-US");
const ratio = (a, b, unit = "") => b ? (a / b).toFixed(1) + unit : "â€”";

function useSimulation(path) {
  const [result, set] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/simulation/" + path, {signal: controller.signal})
      .then(r => r.ok ? r.json() : Promise.reject())
      .then(set).catch(() => { if (!controller.signal.aborted) set(false); });
    return () => controller.abort();
  }, [path]);
  return result;
}

function Filter({label, values, value, change, all=true}) {
  return <select aria-label={label} value={value} onChange={e => change(e.target.value)}>
    {all && <option value="">All {label}</option>}
    {values.map(v => <option key={v}>{v}</option>)}
  </select>;
}

function Table({head, rows}) {
  return <div className="sim-scroll"><table><thead><tr>
    {head.map(x => <th key={x}>{x}</th>)}
  </tr></thead><tbody>{rows.map(([id,...cells]) =>
    <tr key={id}>{cells.map((cell,i) => <td key={head[i]}>{cell ?? "â€”"}</td>)}</tr>
  )}</tbody></table></div>;
}

function SessionDetail({session}) {
  const records = useSimulation("sessions/" + session.id);
  return <section className="sheet">
    <h2>{session.id} Â· {session.topic}</h2>
    <p>{session.date} Â· {session.mode} Â· {session.level} Â· {session.hours} hours Â· {session.status}</p>
    {!records ? <p>{records === false ? "Could not load participation." : "Loadingâ€¦"}</p> :
      <Table head={["Participant","Subject","Attendance","Pre","Post","Rating","Sentiment","Feedback"]}
        rows={records.map(r => [r.id,r.id,r.subject,r.status,r.pre,r.post,r.rating,r.sentiment,r.comment])}/>}
  </section>;
}

function Analytics({sessions}) {
  const sum = key => sessions.reduce((total,s) => total + Number(s[key]),0);
  const n = sum("assessments"), feedback = sum("feedback");
  const stats = [["Sessions",number(sessions.length)],["Attendance",ratio(100*sum("present"),sum("registrations"),"%")],
    ["Learning gain",ratio(sum("post")-sum("pre"),n," pp")],["Feedback rating",ratio(sum("stars"),feedback," / 5")]];
  return <>
    <div className="overview-stats">{stats.map(([label,value]) =>
      <section className="sheet" key={label}><div>{label}<strong>{value}</strong></div></section>)}</div>
    <div className="sheet"><h2>Assessment scores by topic</h2>
      <p>Learning gain is the mean post-test score minus the mean pre-test score, in percentage points.</p>
      <p>{number(n)} assessments Â· {number(sum("present"))} present out of {number(sum("registrations"))} attendance records</p>
      {unique(sessions.map(s=>s.topic)).map(topic => {
        const subset = sessions.filter(s=>s.topic===topic);
        const total = key => subset.reduce((a,s)=>a+Number(s[key]),0);
        return <div className="sim-bars" key={topic}><b>{topic}</b>
          {["pre","post"].map(key => {
            const score = ratio(total(key),total("assessments"));
            return <div key={key}>{key} <meter min="0" max="100" value={Number(score)||0}/>{score}</div>;
          })}</div>;
      })}
    </div>
    <div className="sheet"><h2>Feedback sentiment</h2>
      <p>{number(feedback)} responses Â· {number(sum("positive"))} positive Â· {number(feedback-sum("positive")-sum("negative"))} neutral or other Â· {number(sum("negative"))} negative</p></div>
  </>;
}

function Explorer({data, initialTab}) {
  const [tab, choose] = useState(initialTab);
  const [query, search] = useState("");
  const [topic, setTopic] = useState("");
  const [region, setRegion] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(0);
  const [trainer, setTrainer] = useState("");
  const [detail, setDetail] = useState(null);
  const {trainers,sessions,rankings} = data;
  const people = new Map(trainers.map(t=>[t.id,t]));
  function open(index,id="") {
    choose(index); setTrainer(id); search(""); setPage(0); setTopic(""); setRegion(""); setStatus(""); setDetail(null);
  }
  const filter = setter => value => { setter(value); setPage(0); setDetail(null); };
  const match = text => text.toLowerCase().includes(query.trim().toLowerCase());
  const topics = unique(rankings.map(r=>r.topic));
  const subject = tab===1 || tab===3;
  const visible = tab===1 ? trainers.filter(t =>
    (!trainer || t.id===trainer) && (!topic || t.subjects.some(x=>x.name===topic)) && match(t.id+" "+t.name+" "+t.specializations))
    : tab===3 ? rankings.filter(r=>r.topic===(topic||topics[0]) && (!query || people.get(r.trainer).subjects.some(x=>x.name===query)))
    : sessions.filter(s => (!topic || topic===s.topic) && (!region || region===s.region) &&
      (!status || status===s.status) && (!trainer || trainer===s.trainer) && match([s.id,s.date,s.trainer,people.get(s.trainer).name,s.mode].join(" ")));
  const slice = visible.slice(page*12,page*12+12);
  const subjects = unique(trainers.flatMap(t=>t.subjects.map(x=>x.name)));
  const profile = id => <button className="sim-link" onClick={()=>open(1,id)}>{people.get(id).name} Â· {id}</button>;
  return <>
    <div className="sheet sim-summary">{number(trainers.length)} trainers Â· {number(sessions.length)} sessions Â· {number(data.participants)} participants Â· {number(rankings.length)} ranked matches</div>
    <div className="report-actions sim-tabs">{tabs.map((name,i)=>
      <button key={name} aria-pressed={tab===i} onClick={()=>open(i)}>{name}</button>)}</div>
    <div className="report-actions">
      {trainer && <button className="sim-link" onClick={()=>open(tab)}>{people.get(trainer).name} Ã—</button>}
      {(tab===1||tab===2) && <input aria-label="Search" placeholder={tab===1?"Name, ID or specialization":"Session, trainer, date or mode"} value={query} onChange={e=>filter(search)(e.target.value)}/>}
      <Filter label={tab===1?"subjects":"topics"} values={tab===1?subjects:tab===3?topics:unique(sessions.map(s=>s.topic))}
        value={tab===3?topic||topics[0]:topic} change={filter(setTopic)} all={tab!==3}/>
      {tab===3 && <Filter label="subjects" values={subjects} value={query} change={filter(search)}/>}
      {!subject && <><Filter label="regions" values={unique(sessions.map(s=>s.region))} value={region} change={filter(setRegion)}/>
        <Filter label="statuses" values={unique(sessions.map(s=>s.status))} value={status} change={filter(setStatus)}/></>}
      <button className="sim-link" onClick={()=>open(tab)}>Reset</button>
    </div>
    {tab===3 && <p>Imported topic rankings across all regions. Subject filters narrow the shortlist and preserve the original ranks.</p>}
    {!visible.length ? <p>No matches. Try another filter.</p> : <>
      {tab===0 && <Analytics sessions={visible}/>}
      {tab!==0 && <div className="overview-row"><b>{number(visible.length)} results</b>
        <div className="report-actions"><button disabled={!page} onClick={()=>filter(setPage)(page-1)}>Previous</button>
          {page+1} / {Math.ceil(visible.length/12)}
          <button disabled={(page+1)*12>=visible.length} onClick={()=>filter(setPage)(page+1)}>Next</button></div></div>}
      {tab===1 && <div className="sim-grid">{slice.map(t=>
        <article className="sheet" key={t.id}><small>{t.id} Â· {t.band}</small><h2>{t.name}</h2>
          <p>{t.years} years of experience Â· {t.certification} Â· {t.employment}</p>
          {t.subjects.map(x=><p key={x.name}><b>{x.name}</b> Â· {x.role} Â· {x.level}</p>)}
          <p>Training topics: {t.specializations}</p>
          <p>Rating {t.rating}/5 Â· Gain {t.gain} pp Â· Attendance {t.attendance}%</p>
          <button className="sim-link" onClick={()=>open(2,t.id)}>View sessions â†’</button>
        </article>)}</div>}
      {tab===2 && <>
        {detail && <SessionDetail key={detail.id} session={detail}/>}
        <section className="sheet"><p>Select a session ID for assessments, attendance and feedback.</p>
        <Table head={["Session","Date","Topic","Trainer","Region","Status","Present","Feedback"]}
          rows={slice.map(s=>[s.id,<button className="sim-link" onClick={()=>setDetail(detail===s?null:s)}>{s.id}</button>,s.date,s.topic,profile(s.trainer),s.region,s.status,
            (s.present||0)+" / "+(s.registrations||0),s.feedback||0])}/></section></>}
      {tab===3 && <section className="sheet"><Table head={["Rank","Trainer","Subject expertise","Score","Reason"]}
        rows={slice.map(r=>[r.rank,r.rank,profile(r.trainer),people.get(r.trainer).subjects.map(x=>x.name).join(", "),r.score,r.explanation])}/></section>}
    </>}
  </>;
}

export default function Simulation({trainerFallback = false}) {
  const data = useSimulation("overview");
  return <div className="dashboard"><Sidebar/><div className="dashboard-content"><Navbar/>
    <main className="overview sim">
      <div className="overview-row"><div><h1>{trainerFallback ? "Trainer Profiles" : "Training simulation"}</h1>
        <p>Synthetic data only Â· Separate from READ Foundation reporting</p></div>
        <Link to="/">READ dashboard â†’</Link></div>
      {data ? <Explorer data={data} initialTab={trainerFallback ? 1 : 0}/> : data===false ? <p role="alert">Simulation data unavailable. Check that the training demo package is installed.</p> : <p>Loading simulationâ€¦</p>}
    </main></div></div>;
}
