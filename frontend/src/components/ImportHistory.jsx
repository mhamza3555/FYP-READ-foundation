import { useEffect, useState } from "react";

import {
  FaHistory,
  FaSyncAlt,
  FaExclamationTriangle,
} from "react-icons/fa";

const DATASET_NAMES = {
  trainer_master: "Trainer Master",
  participant_feedback: "Participant Feedback",
  read_foundation: "READ Foundation",
  session_links: "Session links",
};

function formatDate(value) {
  if (!value) return "—";

  return new Date(value).toLocaleString("en-PK", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatLabel(value) {
  if (!value) return "—";

  return value
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function StatusLabel({ value }) {
  const positive = [
    "imported",
    "validated",
    "linked",
  ].includes(value);

  const negative = [
    "validation_failed",
    "rejected",
  ].includes(value);

  return (
    <span
      style={{
        display: "inline-block",
        padding: "6px 10px",
        borderRadius: "8px",
        fontSize: "12px",
        fontWeight: 600,
        whiteSpace: "nowrap",
        background: positive
          ? "var(--success)"
          : negative
          ? "var(--danger)"
          : "var(--soft)",
        color: positive
          ? "var(--positive)"
          : negative
          ? "var(--negative)"
          : "var(--accent)",
      }}
    >
      {formatLabel(value)}
    </span>
  );
}

function ImportHistory({ busy = false }) {
  const [history, setHistory] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    if (busy) return;

    const controller = new AbortController();

    async function loadHistory() {
      setLoading(true);
      setError("");

      try {
        const response = await fetch(
          "/api/imports/history?limit=100",
          {
            credentials: "include",
            cache: "no-store",
            signal: controller.signal,
          }
        );

        if (response.status === 401) {
          throw new Error(
            "Your session has expired. Please log in again."
          );
        }

        if (response.status === 403) {
          throw new Error(
            "Administrator permission is required."
          );
        }

        if (!response.ok) {
          throw new Error(
            `Unable to load import history (${response.status}).`
          );
        }

        const data = await response.json();

        if (
          !Array.isArray(data.batches) ||
          !Array.isArray(data.audit_events)
        ) {
          throw new Error(
            "Unexpected import history response."
          );
        }

        if (!controller.signal.aborted) {
          setHistory(data);
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(
            err.message || "Unable to load import history."
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    loadHistory();

    return () => controller.abort();
  }, [busy, refresh]);

  const batches = history?.batches ?? [];
  const events = history?.audit_events ?? [];

  return (
    <section className="dm-card">
      <div className="dm-report-heading">
        <div>
          <h2>
            <FaHistory /> Dataset Import History
          </h2>

          <p className="dm-description">
            Monitor imports, session assignments and reference data updates.
          </p>
        </div>

        <button
          type="button"
          className="dm-btn dm-btn-secondary"
          disabled={loading || Boolean(busy)}
          onClick={() => setRefresh((value) => value + 1)}
        >
          <FaSyncAlt
            className={loading ? "dm-spin" : ""}
          />

          {loading ? "Loading..." : "Refresh History"}
        </button>
      </div>

      {error && (
        <div className="dm-message dm-error" role="alert">
          <FaExclamationTriangle />

          <span>{error}</span>
        </div>
      )}

      <div className="dm-stat-grid">
        <div className="dm-stat dm-stat-blue">
          <span>Total Dataset Batches</span>
          <h3>{history?.total_batches ?? "—"}</h3>
        </div>

        <div className="dm-stat dm-stat-green">
          <span>Total Audit Events</span>
          <h3>{history?.total_events ?? "—"}</h3>
        </div>

        <div className="dm-stat dm-stat-green">
          <span>Recent Imported Batches</span>

          <h3>
            {history
              ? batches.filter(
                  (batch) => batch.status === "imported"
                ).length
              : "—"}
          </h3>
        </div>

        <div className="dm-stat dm-stat-orange">
          <span>Recent Validation Failures</span>

          <h3>
            {history
              ? events.filter(
                  (event) =>
                    event.outcome === "validation_failed" ||
                    event.outcome === "rejected"
                ).length
              : "—"}
          </h3>
        </div>
      </div>

      {loading && !history && (
        <p className="dm-description">
          Loading import history...
        </p>
      )}

      <div className="dm-table-section">
        <h3>Dataset Batches</h3>

        <p className="dm-description">
          Showing up to 100 most recent dataset batches.
        </p>

        <div className="dm-table-wrapper">
          <table className="dm-table">
            <thead>
              <tr>
                <th>Batch ID</th>
                <th>Filename</th>
                <th>Dataset Type</th>
                <th>Import Date</th>
                <th>Status</th>
              </tr>
            </thead>

            <tbody>
              {batches.map((batch) => (
                <tr key={batch.batch_id}>
                  <td>#{batch.batch_id}</td>

                  <td>{batch.source_filename}</td>

                  <td>
                    {DATASET_NAMES[batch.dataset_family] ||
                      batch.dataset_family}
                  </td>

                  <td>{formatDate(batch.imported_at)}</td>

                  <td>
                    <StatusLabel value={batch.status} />
                  </td>
                </tr>
              ))}

              {!loading && !error && batches.length === 0 && (
                <tr>
                  <td colSpan={5}>
                    No dataset batches found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="dm-table-section">
        <h3>Import Activity Log</h3>

        <p className="dm-description">
          Showing up to 100 most recent authenticated
          dataset validation and import events.
        </p>

        <div className="dm-table-wrapper">
          <table className="dm-table">
            <thead>
              <tr>
                <th>Event</th>
                <th>Recorded by</th>
                <th>Dataset</th>
                <th>Action</th>
                <th>Records</th>
                <th>Valid</th>
                <th>Invalid</th>
                <th>Unlinked</th>
                <th>Errors</th>
                <th>Warnings</th>
                <th>Batch ID</th>
                <th>Date & Time</th>
                <th>Outcome</th>
              </tr>
            </thead>

            <tbody>
              {events.map((event) => (
                <tr key={event.event_id}>
                  <td>#{event.event_id}</td>

                  <td>
                    <strong>{event.username}</strong>
                  </td>

                  <td>
                    {DATASET_NAMES[event.dataset_family] ||
                      event.dataset_family}
                  </td>

                  <td>{formatLabel(event.action)}</td>

                  <td>{event.total_records ?? "—"}</td>

                  <td>{event.valid_records ?? "—"}</td>

                  <td>{event.invalid_records ?? "—"}</td>

                  <td>{event.unlinked_records ?? "—"}</td>

                  <td>{event.errors ?? "—"}</td>

                  <td>{event.warnings ?? "—"}</td>

                  <td>{event.batch_id ?? "—"}</td>

                  <td>{formatDate(event.created_at)}</td>

                  <td>
                    <StatusLabel value={event.outcome} />
                  </td>
                </tr>
              ))}

              {!loading && !error && events.length === 0 && (
                <tr>
                  <td colSpan={13}>
                    No administrator activity recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="dm-report-note">
        Audit logging records authenticated dataset activity.
        Validation does not modify training records.
        Historical imports created before audit logging
        do not have administrator attribution.
      </div>
    </section>
  );
}

export default ImportHistory;