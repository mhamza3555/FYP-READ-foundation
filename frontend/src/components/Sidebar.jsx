import { useState } from "react";

import {
  FaHome,
  FaChalkboardTeacher,
  FaChartBar,
  FaComments,
  FaLightbulb,
  FaCog,
  FaDatabase,
  FaUserCircle,
  FaSignOutAlt,
} from "react-icons/fa";

import { NavLink } from "react-router-dom";

import { useAuth } from "../context/AuthContext";

import "../styles/Sidebar.css";

function Sidebar() {
  const { user, isAdmin, logout } = useAuth();

  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState("");

  const menuItems = [
    {
      path: "/",
      label: "Dashboard",
      icon: FaHome,
    },
    {
      path: "/trainer-profiles",
      label: "Trainer Profiles",
      icon: FaChalkboardTeacher,
    },
    {
      path: "/analytics",
      label: "Analytics",
      icon: FaChartBar,
    },
    {
      path: "/feedback",
      label: "Feedback",
      icon: FaComments,
    },
    {
      path: "/recommendations",
      label: "Recommendations",
      icon: FaLightbulb,
    },
    {
      path: "/dataset-management",
      label: "Dataset Management",
      icon: FaDatabase,
      adminOnly: true,
    },
    {
      path: "/settings",
      label: "Settings",
      icon: FaCog,
      adminOnly: true,
    },
  ];

  async function handleLogout() {
    setLoggingOut(true);
    setLogoutError("");

    try {
      await logout();
    } catch (error) {
      setLogoutError(
        "Unable to log out. Please try again."
      );
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <aside className="sidebar">
      <div className="logo">
        <h1>READ Foundation</h1>

        <p>Training Analytics</p>
      </div>

      <nav>
        {menuItems
          .filter((item) => !item.adminOnly || isAdmin)
          .map((item) => {
            const Icon = item.icon;

            return (
              <NavLink
                key={item.path}
                to={item.path}
                end={item.path === "/"}
                className={({ isActive }) =>
                  isActive
                    ? "menu-item active"
                    : "menu-item"
                }
              >
                <Icon />

                {item.label}
              </NavLink>
            );
          })}
      </nav>

      <div className="sidebar-account">
        <div className="sidebar-account-profile">
          <FaUserCircle />

          <div>
            <strong>{user?.username}</strong>

            <span>
              {isAdmin ? "Administrator" : "Viewer"}
            </span>
          </div>
        </div>

        <button
          className="sidebar-logout"
          onClick={handleLogout}
          disabled={loggingOut}
        >
          <FaSignOutAlt />

          {loggingOut ? "Signing out..." : "Logout"}
        </button>

        {logoutError && (
          <p className="sidebar-logout-error" role="alert">
            {logoutError}
          </p>
        )}
      </div>
    </aside>
  );
}

export default Sidebar;