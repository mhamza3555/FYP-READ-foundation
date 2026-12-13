import { useState } from "react";
import { FiBookOpen, FiLogOut, FiMenu, FiX } from "react-icons/fi";
import { NavLink } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { navigation } from "../navigation";
import "../styles/Sidebar.css";

export default function Sidebar() {
  const { user, isAdmin, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  async function signOut() {
    setBusy(true);
    setError(false);
    try { await logout(); } catch { setError(true); setBusy(false); }
  }
  return <aside className="sidebar" onKeyDown={event => {
    if (event.key === "Escape") setOpen(false);
  }}>
    <div className="brand"><FiBookOpen /><div><b>READ</b>Foundation</div>
      <button className="icon-btn mobile-menu" aria-label="Navigation" aria-controls="nav-panel"
        aria-expanded={open} onClick={() => setOpen(!open)}>{open ? <FiX /> : <FiMenu />}</button>
    </div>
    <div className={open ? "nav-panel expanded" : "nav-panel"} id="nav-panel">
      <nav aria-label="Workspace">
        {navigation(isAdmin).map(([path, label, Icon]) =>
          <NavLink key={path} to={path} end className="menu-item" onClick={() => setOpen(false)}>
            <Icon />{label}
          </NavLink>)}
      </nav>
      <div className="account">
        <b>{user.username.slice(0, 1).toUpperCase()}</b>
        <div>{user.username}<small>{isAdmin ? "Administrator" : "Viewer"}</small></div>
        <button className="icon-btn" title="Log out" aria-label="Log out" disabled={busy} onClick={signOut}><FiLogOut /></button>
      </div>
      {error && <p role="alert">Logout failed. Try again.</p>}
    </div>
  </aside>;
}
