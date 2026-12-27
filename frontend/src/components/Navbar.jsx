import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { FiBell, FiSearch } from "react-icons/fi";
import { useAuth } from "../context/AuthContext";
import { navigation } from "../navigation";
import { usePreference } from "../preferences";
import ThemeToggle from "./ThemeToggle";
import "../styles/Navbar.css";

function Notices({ admin }) {
  const [state, setState] = useState("Checking assessment records…");
  const [enabled] = usePreference("alerts");
  return <div className="nav-pop" role="status">
    <strong>Data updates</strong>
    {enabled === "on" ? <NoticeContent admin={admin} state={state} setState={setState} /> :
      <p>Updates are disabled in this browser.</p>}
    <Link to={admin ? "/settings" : "/analytics"}>{admin ? "Preferences" : "View analytics"}</Link>
  </div>;
}

function NoticeContent({ admin, state, setState }) {
  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/read-foundation/dashboard", { signal: controller.signal, cache: "no-store" })
      .then(res => res.ok ? res.json() : Promise.reject())
      .then(({ overall }) => {
        const pending = overall.count - overall.linked;
        setState(pending ? pending.toLocaleString() + " assessments awaiting verified session links." :
          "All assessments have verified session links.");
      }).catch(() => {
        if (!controller.signal.aborted) setState("Assessment updates unavailable.");
      });
    return () => controller.abort();
  }, [setState]);
  return <><p>{state}</p>{admin && <Link to="/dataset-management">View dataset</Link>}</>;
}

export default function Navbar() {
  const { isAdmin } = useAuth();
  const pages = navigation(isAdmin);
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [panel, setPanel] = useState("");
  const matches = pages.filter(([, name]) => name.toLowerCase().includes(query.trim().toLowerCase()));
  function close() { setPanel(""); setQuery(""); }
  return <><header className="navbar" onBlur={event => {
    if (!event.currentTarget.contains(event.relatedTarget)) close();
  }} onKeyDown={event => { if (event.key === "Escape") close(); }}>
    <div className="breadcrumb">Workspace <span>/</span> <b>{pages.find(([path]) => path === pathname)?.[1]}</b></div>
    <form role="search" onSubmit={event => {
      event.preventDefault();
      if (matches.length) { navigate(matches[0][0]); close(); }
    }}>
      <FiSearch />
      <input type="search" aria-label="Search pages" placeholder="Search pages" value={query}
        onFocus={() => setPanel("search")} onClick={() => setPanel("search")}
        onChange={event => { setQuery(event.target.value); setPanel("search"); }} />
      {panel === "search" && <div className="nav-pop">
        {matches.map(([path, name]) => <Link key={path} to={path} onClick={close}>{name}</Link>)}
        {!matches.length && <p>No matching pages</p>}
      </div>}
    </form>
    <ThemeToggle />
    <button className="icon-btn" aria-label="Data updates" aria-expanded={panel === "updates"}
      onClick={() => setPanel(panel === "updates" ? "" : "updates")}><FiBell /></button>
    {panel === "updates" && <Notices admin={isAdmin} />}
  </header><div style={{color:"var(--accent)",background:"var(--soft)",padding:"8px 22px",fontSize:13}}>AJK · 2024–2025 · Simulated records and generated attendance</div></>;
}
