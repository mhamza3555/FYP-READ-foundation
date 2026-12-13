import {
  useState,
  useEffect,
} from "react";

import {
  FaUsers,
  FaUserPlus,
  FaUserShield,
  FaKey,
  FaSyncAlt,
  FaCheckCircle,
  FaExclamationTriangle,
} from "react-icons/fa";

import { usePreference } from "../preferences";
import Sidebar from "../components/Sidebar";
import Navbar from "../components/Navbar";
import SettingCard from "../components/SettingCard";

import { useAuth } from "../context/AuthContext";

import "../styles/Settings.css";

const API_URL = "/api/admin/users";

async function apiRequest(path = "", options = {}) {
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    credentials: "include",
    cache: "no-store",
    headers: {
      ...(options.body
        ? { "Content-Type": "application/json" }
        : {}),
      ...options.headers,
    },
  });

  const data = await response.json().catch(() => null);

  if (response.status === 401) {
    throw new Error(
      "Your session has expired. Please log in again."
    );
  }

  if (response.status === 403) {
    throw new Error(
      typeof data?.detail === "string"
        ? data.detail
        : "Administrator permission required."
    );
  }

  if (!response.ok) {
    throw new Error(
      typeof data?.detail === "string"
        ? data.detail
        : `Request failed (${response.status}).`
    );
  }

  if (!data || typeof data !== "object") {
    throw new Error("Unexpected backend response.");
  }

  return data;
}

function formatDate(value) {
  if (!value) return "—";

  return new Date(value).toLocaleString("en-PK", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function RoleLabel({ role }) {
  return (
    <span
      style={{
        display: "inline-block",
        padding: "6px 10px",
        borderRadius: "8px",
        fontSize: "12px",
        fontWeight: 600,
        background:
          role === "admin" ? "var(--soft)" : "var(--raised)",
        color:
          role === "admin" ? "var(--accent)" : "var(--muted)",
      }}
    >
      {role === "admin" ? "Administrator" : "Viewer"}
    </span>
  );
}

function AccountStatus({ active }) {
  return (
    <span
      style={{
        display: "inline-block",
        padding: "6px 10px",
        borderRadius: "8px",
        fontSize: "12px",
        fontWeight: 600,
        background: active ? "var(--success)" : "var(--danger)",
        color: active ? "var(--positive)" : "var(--negative)",
      }}
    >
      {active ? "Active" : "Inactive"}
    </span>
  );
}

function Settings() {
  const { user } = useAuth();

  const [alerts, setAlerts] = usePreference("alerts");
  const [theme, setTheme] = usePreference("theme");
  const [motion, setMotion] = usePreference("motion");

  const [accounts, setAccounts] =
    useState(null);

  const [loading, setLoading] =
    useState(true);

  const [busy, setBusy] =
    useState(false);

  const [error, setError] =
    useState("");

  const [success, setSuccess] =
    useState("");

  const [newUsername, setNewUsername] =
    useState("");

  const [newPassword, setNewPassword] =
    useState("");

  const [newRole, setNewRole] =
    useState("viewer");

  const [resetUserId, setResetUserId] =
    useState("");

  const [resetPassword, setResetPassword] =
    useState("");

  const [confirmPassword, setConfirmPassword] =
    useState("");

  const [revision, refresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function loadUsers(signal) {

      try {
        const data = await apiRequest("", { signal });

        if (!Array.isArray(data.users)) {
          throw new Error(
            "Unexpected user management response."
          );
        }

        if (!signal?.aborted) setAccounts(data);
      } catch (err) {
        if (!signal?.aborted) setError(
          err.message || "Unable to load users."
        );
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    }
    loadUsers(controller.signal);
    return () => controller.abort();
  }, [revision]);

  function reloadUsers() {
    setLoading(true);
    setError("");
    refresh(n => n + 1);
  }

  async function handleCreateUser(event) {
    event.preventDefault();

    if (busy) return;

    setError("");
    setSuccess("");

    if (!newUsername.trim()) {
      setError("Please enter a username.");
      return;
    }

    if (
      newPassword.length < 12 ||
      newPassword.length > 128
    ) {
      setError(
        "Password must contain 12 to 128 characters."
      );
      return;
    }

    if (
      newRole === "admin" &&
      !window.confirm(
        "Create an account with full administrator privileges?"
      )
    ) {
      return;
    }

    setBusy(true);

    try {
      const data = await apiRequest("", {
        method: "POST",
        body: JSON.stringify({
          username: newUsername.trim(),
          password: newPassword,
          role: newRole,
        }),
      });

      setSuccess(data.message);

      setNewUsername("");
      setNewPassword("");
      setNewRole("viewer");

      reloadUsers();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleUpdateUser(
    account,
    changes
  ) {
    if (busy) return;

    if (account.username === user?.username) {
      setError(
        "You cannot modify your own role or account status."
      );
      return;
    }

    let message = `Update account ${account.username}?`;

    if ("is_active" in changes) {
      message = changes.is_active
        ? `Activate ${account.username}?`
        : `Deactivate ${account.username}? Existing sessions will be revoked.`;
    }

    if ("role" in changes) {
      message =
        `Change ${account.username}'s role to ` +
        `${changes.role}? Existing sessions will be revoked.`;
    }

    if (!window.confirm(message)) return;

    setBusy(true);
    setError("");
    setSuccess("");

    try {
      const data = await apiRequest(
        `/${account.user_id}`,
        {
          method: "PATCH",
          body: JSON.stringify(changes),
        }
      );

      setSuccess(data.message);

      reloadUsers();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleResetPassword(event) {
    event.preventDefault();

    if (busy) return;

    setError("");
    setSuccess("");

    if (!resetUserId) {
      setError("Please select a user.");
      return;
    }

    if (
      resetPassword.length < 12 ||
      resetPassword.length > 128
    ) {
      setError(
        "Password must contain 12 to 128 characters."
      );
      return;
    }

    if (resetPassword !== confirmPassword) {
      setError("The passwords do not match.");
      return;
    }

    const confirmed = window.confirm(
      "Reset this user's password? " +
      "Existing login sessions will be revoked."
    );

    if (!confirmed) return;

    setBusy(true);

    try {
      const data = await apiRequest(
        `/${resetUserId}/reset-password`,
        {
          method: "POST",
          body: JSON.stringify({
            password: resetPassword,
          }),
        }
      );

      setSuccess(data.message);

      setResetUserId("");

      reloadUsers();
    } catch (err) {
      setError(err.message);
    } finally {
      setResetPassword("");
      setConfirmPassword("");
      setBusy(false);
    }
  }

  const registeredUsers = accounts?.users ?? [];

  const otherUsers = registeredUsers.filter(
    (account) =>
      account.username !== user?.username
  );

  const buttonStyle = {
    margin: "4px",
    padding: "8px 12px",
    fontSize: "12px",
    whiteSpace: "nowrap",
  };

  return (
    <div className="dashboard">
      <Sidebar />

      <div className="dashboard-content">
        <Navbar />

        <div className="settings-page">
          <div className="settings-header">
            <h1>Settings</h1>

            <p>
              Manage accounts, administrator permissions,
              security and application configuration.
            </p>
          </div>

          <div className="settings-grid">
            <SettingCard title="Administrator Account">
              <div className="setting-item">
                <label>Username</label>

                <input
                  type="text"
                  value={user?.username ?? ""}
                  readOnly
                />
              </div>

              <div className="setting-item">
                <label>Role</label>

                <input
                  type="text"
                  value="Administrator"
                  readOnly
                />
              </div>

              <div className="setting-item">
                <label>Organization</label>

                <input
                  type="text"
                  value="READ Foundation"
                  readOnly
                />
              </div>

              <p className="settings-note">
                <FaUserShield /> Authenticated administrator
                account.
              </p>
            </SettingCard>

            <SettingCard title="User Management Overview">
              <div className="setting-item">
                <label>Total Registered Users</label>

                <input
                  type="text"
                  value={accounts?.total_users ?? "—"}
                  readOnly
                />
              </div>

              <div className="setting-item">
                <label>Active Accounts</label>

                <input
                  type="text"
                  value={accounts?.active_users ?? "—"}
                  readOnly
                />
              </div>

              <div className="setting-item">
                <label>Administrators</label>

                <input
                  type="text"
                  value={accounts?.administrators ?? "—"}
                  readOnly
                />
              </div>

              <div className="setting-item">
                <label>Viewers</label>

                <input
                  type="text"
                  value={accounts?.viewers ?? "—"}
                  readOnly
                />
              </div>

              <button
                type="button"
                className="settings-btn"
                disabled={loading || busy}
                onClick={reloadUsers}
              >
                <FaSyncAlt />{" "}
                {loading ? "Loading..." : "Refresh Users"}
              </button>
            </SettingCard>
          </div>

          {error && (
            <div
              role="alert"
              style={{
                background: "var(--danger)",
                color: "var(--negative)",
                padding: "16px",
                borderRadius: "10px",
                margin: "20px 0",
              }}
            >
              <FaExclamationTriangle /> {error}
            </div>
          )}

          {success && (
            <div
              role="status"
              style={{
                background: "var(--success)",
                color: "var(--positive)",
                padding: "16px",
                borderRadius: "10px",
                margin: "20px 0",
              }}
            >
              <FaCheckCircle /> {success}
            </div>
          )}

          <div style={{ marginTop: "24px" }}>
            <SettingCard title="Registered Users">
              <p className="settings-note">
                <FaUsers /> Manage administrator and viewer
                accounts.
              </p>

              {loading && !accounts && (
                <p>Loading registered users...</p>
              )}

              <div
                style={{
                  overflowX: "auto",
                  width: "100%",
                }}
              >
                <table
                  style={{
                    width: "100%",
                    borderCollapse: "collapse",
                    fontSize: "14px",
                  }}
                >
                  <thead>
                    <tr
                      style={{
                        background: "var(--raised)",
                        textAlign: "left",
                      }}
                    >
                      {[
                        "ID",
                        "Username",
                        "Role",
                        "Status",
                        "Created",
                        "Actions",
                      ].map((heading) => (
                        <th
                          key={heading}
                          style={{
                            padding: "14px",
                            whiteSpace: "nowrap",
                          }}
                        >
                          {heading}
                        </th>
                      ))}
                    </tr>
                  </thead>

                  <tbody>
                    {registeredUsers.map((account) => {
                      const isCurrentUser =
                        account.username === user?.username;

                      return (
                        <tr
                          key={account.user_id}
                          style={{
                            borderBottom:
                              "1px solid var(--line)",
                          }}
                        >
                          <td style={{ padding: "14px" }}>
                            #{account.user_id}
                          </td>

                          <td style={{ padding: "14px" }}>
                            <strong>
                              {account.username}
                            </strong>

                            {isCurrentUser && (
                              <small
                                style={{
                                  display: "block",
                                  color: "var(--muted)",
                                }}
                              >
                                Current account
                              </small>
                            )}
                          </td>

                          <td style={{ padding: "14px" }}>
                            <RoleLabel
                              role={account.role}
                            />
                          </td>

                          <td style={{ padding: "14px" }}>
                            <AccountStatus
                              active={account.is_active}
                            />
                          </td>

                          <td style={{ padding: "14px" }}>
                            {formatDate(account.created_at)}
                          </td>

                          <td style={{ padding: "10px" }}>
                            {isCurrentUser ? (
                              <span
                                style={{
                                  color: "var(--muted)",
                                  fontSize: "12px",
                                }}
                              >
                                Protected account
                              </span>
                            ) : (
                              <>
                                <button
                                  type="button"
                                  className="settings-btn"
                                  style={buttonStyle}
                                  disabled={busy || loading}
                                  onClick={() =>
                                    handleUpdateUser(
                                      account,
                                      {
                                        role:
                                          account.role ===
                                          "admin"
                                            ? "viewer"
                                            : "admin",
                                      }
                                    )
                                  }
                                >
                                  {account.role === "admin"
                                    ? "Make Viewer"
                                    : "Make Admin"}
                                </button>

                                <button
                                  type="button"
                                  className="settings-btn"
                                  disabled={busy || loading}
                                  style={{
                                    ...buttonStyle,
                                    background:
                                      account.is_active
                                        ? "var(--negative)"
                                        : "var(--positive)",
                                    color: "var(--card)",
                                  }}
                                  onClick={() =>
                                    handleUpdateUser(
                                      account,
                                      {
                                        is_active:
                                          !account.is_active,
                                      }
                                    )
                                  }
                                >
                                  {account.is_active
                                    ? "Deactivate"
                                    : "Activate"}
                                </button>
                              </>
                            )}
                          </td>
                        </tr>
                      );
                    })}

                    {!loading &&
                      accounts &&
                      registeredUsers.length === 0 && (
                        <tr>
                          <td
                            colSpan={6}
                            style={{ padding: "16px" }}
                          >
                            No registered users found.
                          </td>
                        </tr>
                      )}
                  </tbody>
                </table>
              </div>

              <p className="settings-note">
                Your current administrator account is
                protected from self-deactivation and
                self-demotion.
              </p>
            </SettingCard>
          </div>

          <div
            className="settings-grid"
            style={{ marginTop: "24px" }}
          >
            <SettingCard title="Create New User">
              <form onSubmit={handleCreateUser}>
                <fieldset
                  disabled={busy || loading}
                  style={{
                    border: 0,
                    padding: 0,
                    minWidth: 0,
                  }}
                >
                  <div className="setting-item">
                    <label htmlFor="new-username">
                      Username
                    </label>

                    <input
                      id="new-username"
                      type="text"
                      placeholder="Enter username"
                      value={newUsername}
                      minLength={3}
                      maxLength={100}
                      autoComplete="off"
                      required
                      onChange={(event) =>
                        setNewUsername(event.target.value)
                      }
                    />
                  </div>

                  <div className="setting-item">
                    <label htmlFor="new-password">
                      Password
                    </label>

                    <input
                      id="new-password"
                      type="password"
                      placeholder="Minimum 12 characters"
                      value={newPassword}
                      minLength={12}
                      maxLength={128}
                      autoComplete="new-password"
                      required
                      onChange={(event) =>
                        setNewPassword(event.target.value)
                      }
                    />
                  </div>

                  <div className="setting-item">
                    <label htmlFor="new-role">
                      Account Role
                    </label>

                    <select
                      id="new-role"
                      value={newRole}
                      onChange={(event) =>
                        setNewRole(event.target.value)
                      }
                      style={{
                        width: "100%",
                        padding: "12px",
                        border: "1px solid var(--edge)",
                        borderRadius: "8px",
                        background: "var(--card)",
                        color: "var(--text)",
                      }}
                    >
                      <option value="viewer">
                        Viewer
                      </option>

                      <option value="admin">
                        Administrator
                      </option>
                    </select>
                  </div>

                  <button
                    type="submit"
                    className="settings-btn save"
                    disabled={busy || loading}
                  >
                    <FaUserPlus /> Create User
                  </button>
                </fieldset>
              </form>

              <p className="settings-note">
                Passwords are hashed before being stored
                in the database.
              </p>
            </SettingCard>

            <SettingCard title="Reset User Password">
              <form onSubmit={handleResetPassword}>
                <fieldset
                  disabled={busy || loading}
                  style={{
                    border: 0,
                    padding: 0,
                    minWidth: 0,
                  }}
                >
                  <div className="setting-item">
                    <label htmlFor="reset-user">
                      Select User
                    </label>

                    <select
                      id="reset-user"
                      value={resetUserId}
                      required
                      onChange={(event) =>
                        setResetUserId(event.target.value)
                      }
                      style={{
                        width: "100%",
                        padding: "12px",
                        border: "1px solid var(--edge)",
                        borderRadius: "8px",
                        background: "var(--card)",
                        color: "var(--text)",
                      }}
                    >
                      <option value="">
                        Select an account
                      </option>

                      {otherUsers.map((account) => (
                        <option
                          key={account.user_id}
                          value={account.user_id}
                        >
                          {account.username} ({account.role})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="setting-item">
                    <label htmlFor="reset-password">
                      New Password
                    </label>

                    <input
                      id="reset-password"
                      type="password"
                      placeholder="Minimum 12 characters"
                      value={resetPassword}
                      minLength={12}
                      maxLength={128}
                      autoComplete="new-password"
                      required
                      onChange={(event) =>
                        setResetPassword(event.target.value)
                      }
                    />
                  </div>

                  <div className="setting-item">
                    <label htmlFor="confirm-password">
                      Confirm Password
                    </label>

                    <input
                      id="confirm-password"
                      type="password"
                      value={confirmPassword}
                      minLength={12}
                      maxLength={128}
                      autoComplete="new-password"
                      required
                      onChange={(event) =>
                        setConfirmPassword(
                          event.target.value
                        )
                      }
                    />
                  </div>

                  <button
                    type="submit"
                    className="settings-btn save"
                    disabled={busy || loading}
                  >
                    <FaKey /> Reset Password
                  </button>
                </fieldset>
              </form>

              <p className="settings-note">
                Resetting another user's password revokes
                their existing stored login sessions.
              </p>
            </SettingCard>

            <SettingCard title="Preferences">
              {[
                ["Dark mode", theme === "dark", on => setTheme(on ? "dark" : "light")],
                ["Interface animations", motion === "on", on => setMotion(on ? "on" : "off")],
                ["Show assessment updates", alerts === "on", on => setAlerts(on ? "on" : "off")],
              ].map(([name, checked, update]) => (
                <label key={name} className="toggle-item">
                  {name}
                  <input type="checkbox" checked={checked} onChange={e => update(e.target.checked)} />
                </label>
              ))}
              <p className="settings-note">
                Preferences apply across this browser. System reduced motion takes priority.
              </p>
            </SettingCard>

            <SettingCard title="Analytics Configuration">
              <div className="setting-item">
                <label>Data Source</label>

                <input
                  type="text"
                  value="Neon PostgreSQL / READ Foundation"
                  readOnly
                />
              </div>

              <div className="setting-item">
                <label>Recommendation Method</label>

                <input
                  type="text"
                  value="Rule-based data analysis"
                  readOnly
                />
              </div>

              <div className="setting-item">
                <label>Feedback Theme Analysis</label>

                <input
                  type="text"
                  value="Keyword-based extraction"
                  readOnly
                />
              </div>

              <p className="settings-note">
                Current analytics configuration.
              </p>
            </SettingCard>

            <SettingCard title="Security">
              <p className="settings-note">
                Administrator-only account management
                is enforced by the backend.
              </p>

              <p className="settings-note">
                Passwords use secure hashing. Account
                changes revoke the affected user's
                existing stored sessions.
              </p>

              <p className="settings-note">
                Dataset uploads and import history
                are restricted to administrators.
              </p>

              <p className="settings-note">
                Changing your own password requires
                a separate account security workflow.
              </p>
            </SettingCard>
          </div>
        </div>
      </div>
    </div>
  );
}

export default Settings;
