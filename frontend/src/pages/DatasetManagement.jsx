import { useEffect, useState } from "react";
import Navbar from "../components/Navbar";
import Sidebar from "../components/Sidebar";
import "../styles/TrainerMatches.css";

export default function DatasetManagement() {
  const [data,setData] = useState(null);
  const [error,setError] = useState(false);
  useEffect(()=>{
    fetch("/api/ajk/source").then(r=>{if (!r.ok) throw Error();return r.json();})
      .then(setData).catch(()=>setError(true));
  },[]);
  return <div className="dashboard"><Sidebar/><div className="dashboard-content"><Navbar/>
    <main className="trainer-match" style={{padding:24}}>
      <h1>Active dataset</h1>
      <fieldset><h2>AJK_All_14_Expanded_Simulation.zip</h2>
        <p>Simulated workshops with generated daily attendance. SIM- IDs mark additional synthetic profiles and records. All pages use this archive. Uploads from other sources are disabled.</p>
        {data ? <dl>{Object.entries(data).map(([name,value])=><div key={name}>
          <dt>{name.replaceAll("_"," ").toUpperCase()}</dt><dd>{value.toLocaleString()}</dd>
        </div>)}</dl> : <p role="status">{error?"Unable to read AJK data.":"Checking source…"}</p>}
        <p>Each visit represents one teacher attending a workshop. A visit can have evaluations for multiple trainers.</p>
      </fieldset>
    </main>
  </div></div>;
}
