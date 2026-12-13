import { useEffect, useState } from "react";

const datasetNames = {
  trainer_master: "Trainer master",
  read_foundation: "READ assessments",
  participant_feedback: "Participant feedback",
};

export function TrainingScreen({ report }) {
  const classes = Object.entries(report.class_counts);
  return (
    <div className="dm-screen">
      <div className="dm-report-heading">
        <strong>{report.target.replaceAll("_", " ")}</strong>
        <span className={`dm-status ${report.ready_for_training ? "dm-status-valid" : "dm-status-review"}`}>
          {report.ready_for_training ? "Passed screening" : "Training on hold"}
        </span>
      </div>
      <p>
        {report.complete_rows.toLocaleString()} of {report.total_rows.toLocaleString()} complete rows
        {" · "}{report.varying_features.length} of {report.features.length} varying features
        {" · "}{report.target_values} distinct outcomes
      </p>
      {classes.length > 0 && (
        <p>{classes.map(([label, count]) => `${label} ${count.toLocaleString()}`).join(" · ")}</p>
      )}
      {report.reasons.length > 0 && (
        <ul className="dm-guidelines">
          {report.reasons.map((reason) => <li key={reason}>{reason}</li>)}
        </ul>
      )}
    </div>
  );
}

export default function BatchQuality({ busy }) {
  const [batches, setBatches] = useState(null);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [downloading, setDownloading] = useState(null);

  useEffect(() => {
    if (busy) return;
    const controller = new AbortController();
    async function loadReports() {
      try {
        const response = await fetch("/api/imports/quality", {
          credentials: "include",
          cache: "no-store",
          signal: controller.signal,
        });
        if (!response.ok) throw new Error("Could not load the batch reports. Check your administrator session.");
        const data = await response.json();
        if (!controller.signal.aborted) {
          setBatches(data.batches);
          setError("");
        }
      } catch (err) {
        if (!controller.signal.aborted) setError(err.message);
      }
    }
    loadReports();
    return () => controller.abort();
  }, [busy, refresh]);

  async function downloadRegister(id) {
    setDownloading(id);
    setError("");
    try {
      const response = await fetch(`/api/imports/register/${id}`, {
        credentials: "include",
        cache: "no-store",
      });
      if (!response.ok) {
        const problem = await response.json().catch(() => null);
        throw new Error(problem?.detail || "Could not download the register.");
      }
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = `session-register-${id}.xlsx`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setError(err.message);
    } finally {
      setDownloading(null);
    }
  }

  return (
    <section className="dm-card">
      <div className="dm-report-heading">
        <h2>Batch quality and session links</h2>
        <button type="button" className="dm-btn dm-btn-secondary"
          disabled={busy || downloading !== null}
          onClick={() => setRefresh((value) => value + 1)}>
          Refresh reports
        </button>
      </div>
      <p className="dm-description">
        Download a register, complete the confirmed rows and upload it above as
        <strong> Confirmed session links</strong>. The workbook includes a trainer directory.
      </p>
      {error && <p role="alert" className="dm-message dm-error">{error}</p>}
      {!batches && !error && <p role="status">Loading reports…</p>}
      {batches?.length === 0 && <p>Reports appear after the first import.</p>}
      {batches?.map((batch) => (
        <article key={batch.batch_id} className="dm-batch">
          <div className="dm-report-heading">
            <div>
              <strong>#{batch.batch_id} · {datasetNames[batch.family]}</strong>
              <p className="dm-filename">{batch.filename}</p>
            </div>
            {batch.unlinked > 0 && (
              <button type="button" className="dm-btn dm-btn-secondary"
                onClick={() => downloadRegister(batch.batch_id)}
                disabled={busy || downloading !== null}>
                {downloading === batch.batch_id ? "Preparing…" : `Download register (${batch.unlinked.toLocaleString()})`}
              </button>
            )}
          </div>
          <TrainingScreen report={batch} />
        </article>
      ))}
      <details className="dm-report-note">
        <summary>How the training screen works</summary>
        <p>
          Each batch needs 30 complete rows, two varying features, two distinct outcomes
          and verified links for trainer-level analysis. For sentiment, each class needs
          at least 10% of complete rows. Neutral includes mixed feedback.
        </p>
        <p>These initial thresholds help identify issues before model evaluation. Valid records can still be stored for review.</p>
      </details>
    </section>
  );
}
