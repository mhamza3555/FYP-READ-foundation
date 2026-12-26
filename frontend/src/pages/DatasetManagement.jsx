import Navbar from "../components/Navbar";
import { useState, useRef } from "react";

import {
  FaCloudUploadAlt,
  FaDatabase,
  FaFileExcel,
  FaCheckCircle,
  FaExclamationTriangle,
  FaTimes,
  FaShieldAlt,
  FaSyncAlt,
} from "react-icons/fa";

import Sidebar from "../components/Sidebar";
import SimulationImport from "../components/SimulationImport";
import ImportHistory from "../components/ImportHistory";
import BatchQuality, { TrainingScreen } from "../components/BatchQuality";

import "../styles/DatasetManagement.css";

const MAX_FILE_SIZE = 5 * 1024 * 1024;

const DATASET_TYPES = [
  {
    value: "trainer_master",
    label: "Trainer Master Dataset",
    description:
      "Import trainer profiles and historical performance metrics.",
  },
  {
    value: "participant_feedback",
    label: "Participant Feedback Dataset",
    description:
      "Import participant feedback for analysis. Unverified records remain in staging.",
  },
  {
    value: "read_foundation",
    label: "READ Foundation Dataset",
    description:
      "Save validated assessments and attendance for session review.",
  },
  {
    value: "session_links",
    label: "Confirmed session links",
    description:
      "Upload the completed Excel register from Batch quality and session links.",
  },
];

function DatasetManagement() {
  const [datasetFamily, setDatasetFamily] =
    useState("trainer_master");

  const [file, setFile] = useState(null);

  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [busy, setBusy] = useState("");
  const [dragging, setDragging] = useState(false);

  const [authorized, setAuthorized] = useState(false);
  const [validated, setValidated] = useState(false);

  const fileInput = useRef(null);

  const selectedDataset = DATASET_TYPES.find(
    (item) => item.value === datasetFamily
  );

  const canImport =
    validated &&
    report?.ready_for_import === true &&
    report?.applied !== true;

  function resetResults() {
    setReport(null);
    setError("");
    setSuccess("");
    setAuthorized(false);
    setValidated(false);
  }

  function selectFile(selectedFile) {
    if (!selectedFile || busy) return;

    resetResults();
    setFile(null);

    if (!selectedFile.name.toLowerCase().endsWith(".xlsx")) {
      setError("Please select a valid Excel (.xlsx) file.");
      return;
    }

    if (selectedFile.size > MAX_FILE_SIZE) {
      setError("File size must not exceed 5 MB.");
      return;
    }

    if (selectedFile.size === 0) {
      setError("The selected file is empty.");
      return;
    }

    setFile(selectedFile);
  }

  function handleFileChange(event) {
    selectFile(event.target.files?.[0]);
    event.target.value = "";
  }

  function handleDrop(event) {
    event.preventDefault();
    setDragging(false);

    if (!busy) {
      selectFile(event.dataTransfer.files?.[0]);
    }
  }

  function removeFile() {
    setFile(null);
    resetResults();

    if (fileInput.current) {
      fileInput.current.value = "";
    }
  }

  async function processDataset(apply = false) {
    if (busy) return;

    setError("");
    setSuccess("");

    if (!file) {
      setError("Please select an Excel file first.");
      return;
    }

    if (apply && (!canImport || !authorized)) {
      setError(
        "Validate the dataset and confirm storage authorization first."
      );
      return;
    }

    if (apply) {
      const confirmed = window.confirm(
        "Import this dataset into the connected database? " +
        "This action will save the records."
      );

      if (!confirmed) return;
    }

    setBusy(apply ? "import" : "validate");
    setValidated(false);
    setReport(null);

    if (!apply) {
      setAuthorized(false);
    }

    const formData = new FormData();

    formData.append("dataset_family", datasetFamily);
    formData.append("apply", String(apply));

    formData.append(
      "authorized_for_storage",
      String(apply && authorized)
    );

    formData.append("file", file);

    try {
      const response = await fetch(
        "/api/imports/upload",
        {
          method: "POST",
          credentials: "include",
          body: formData,
        }
      );

      const data = await response.json().catch(() => null);

      if (!response.ok) {
        const detail = data?.detail;

        if (response.status === 401) {
          throw new Error(
            "Your session has expired. Please log in again."
          );
        }

        if (response.status === 403) {
          throw new Error(
            typeof detail === "string"
              ? detail
              : "Administrator permission is required."
          );
        }

        if (
          detail &&
          typeof detail === "object" &&
          !Array.isArray(detail)
        ) {
          if ("total_records" in detail) {
            setReport(detail);
          }

          if (Array.isArray(detail.missing_columns)) {
            throw new Error(
              "Required columns are missing: " +
              detail.missing_columns.join(", ")
            );
          }

          throw new Error(
            detail.message ||
            "The dataset could not be imported."
          );
        }

        if (Array.isArray(detail)) {
          throw new Error(
            detail
              .map((item) => item.msg || "Validation error")
              .join("; ")
          );
        }

        throw new Error(
          typeof detail === "string"
            ? detail
            : `Request failed (${response.status}).`
        );
      }

      if (
        !data ||
        typeof data !== "object" ||
        !("total_records" in data)
      ) {
        throw new Error(
          "Unexpected response from the backend."
        );
      }

      setReport(data);

      if (data.applied === true) {
        setSuccess(
          data.message || "Dataset saved successfully."
        );

        setAuthorized(false);
      } else if (apply) {
        setError(
          "The backend did not confirm that the import was applied."
        );
      } else if (data.ready_for_import === true) {
        setValidated(true);

        setSuccess(
          datasetFamily === "session_links"
            ? data.message
            : "Validation successful. Dataset is ready for import."
        );
      } else if (data.invalid_records > 0) {
        setError(
          "Validation completed with errors. Review the report below."
        );
      } else {
        setSuccess(
          data.message || "Validation completed."
        );
      }
    } catch (err) {
      setError(
        err instanceof TypeError
          ? "Unable to connect to the backend. Check that FastAPI is running."
          : err.message
      );

      setAuthorized(false);
    } finally {
      setBusy("");
    }
  }

  const statistics = [
    {
      label: "Total Records",
      value: report?.total_records ?? 0,
      type: "blue",
    },
    {
      label: "Valid Records",
      value: report?.valid_records ?? 0,
      type: "green",
    },
    {
      label: "Invalid Records",
      value: report?.invalid_records ?? 0,
      type: "red",
    },
    {
      label: "Unlinked Records",
      value: report?.unlinked_records ?? 0,
      type: "orange",
    },
    {
      label: "Errors",
      value: report?.errors ?? 0,
      type: "red",
    },
    {
      label: "Warnings",
      value: report?.warnings ?? 0,
      type: "orange",
    },
  ];

  return (
    <div className="dashboard">
      <Sidebar />

      <div className="dashboard-content">
        <Navbar />
        <main className="dm-main">
        <header className="dm-header">
          <div>
            <h1>Dataset Management</h1>

            <p>
              Upload, validate and manage training datasets
              securely.
            </p>
          </div>

          <div className="dm-header-icon">
            <FaDatabase />
          </div>
        </header>

        <SimulationImport busy={busy} setBusy={setBusy} />
        <div className="dm-notice">
          <FaShieldAlt />

          <div>
            <strong>Secure Dataset Import</strong>

            <p>
              Dataset uploads are restricted to authorized
              administrators. Files are validated before
              import. Validation previews do not modify training records in
              the database.
            </p>
          </div>
        </div>

        <section className="dm-card">
          <h2>Upload Dataset</h2>

          <p className="dm-description">
            Select your dataset type and upload an Excel file.
          </p>

          <fieldset
            className="dm-fields"
            disabled={Boolean(busy)}
          >
            <div className="dm-form-group">
              <label htmlFor="dataset-family">
                Dataset Type
              </label>

              <select
                id="dataset-family"
                value={datasetFamily}
                onChange={(event) => {
                  setDatasetFamily(event.target.value);
                  removeFile();
                }}
              >
                {DATASET_TYPES.map((dataset) => (
                  <option
                    key={dataset.value}
                    value={dataset.value}
                  >
                    {dataset.label}
                  </option>
                ))}
              </select>

              <small>
                {selectedDataset?.description}
              </small>
            </div>

            <input
              ref={fileInput}
              type="file"
              accept=".xlsx"
              onChange={handleFileChange}
              hidden
            />

            <div
              className={`dm-dropzone ${
                dragging ? "dm-dragging" : ""
              }`}
              onDragOver={(event) => {
                event.preventDefault();

                if (!busy) {
                  setDragging(true);
                }
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={handleDrop}
            >
              <FaCloudUploadAlt
                className="dm-upload-icon"
              />

              <h3>Drag and drop your Excel file</h3>

              <p>or select a file from your computer</p>

              <button
                type="button"
                className="dm-btn dm-btn-secondary"
                onClick={() => fileInput.current?.click()}
              >
                Browse Files
              </button>

              <small>
                Supported format: .xlsx | Maximum size: 5 MB
              </small>
            </div>

            {file && (
              <div className="dm-selected-file">
                <FaFileExcel className="dm-file-icon" />

                <div className="dm-file-details">
                  <strong>{file.name}</strong>

                  <span>
                    {(file.size / 1024).toFixed(2)} KB
                  </span>
                </div>

                <button
                  type="button"
                  className="dm-remove-file"
                  aria-label="Remove selected file"
                  onClick={removeFile}
                >
                  <FaTimes />
                </button>
              </div>
            )}

            {datasetFamily === "read_foundation" && (
              <div className="dm-message dm-warning">
                Each row needs a unique district and serial number within the file.
                New batches enter assessment analytics as their session links are confirmed.
              </div>
            )}

            {canImport && (
              <label className="dm-authorization">
                <input
                  type="checkbox"
                  checked={authorized}
                  onChange={(event) =>
                    setAuthorized(event.target.checked)
                  }
                />

                <span>
                  {datasetFamily === "session_links"
                    ? "I checked these assignments against the training register and am authorized to save them."
                    : "I am authorized to upload and store this dataset."}
                </span>
              </label>
            )}

            <div className="dm-actions">
              <button
                type="button"
                className="dm-btn dm-btn-primary"
                disabled={Boolean(busy) || !file}
                onClick={() => processDataset(false)}
              >
                {busy === "validate" ? (
                  <>
                    <FaSyncAlt className="dm-spin" />
                    Validating...
                  </>
                ) : (
                  <>
                    <FaCheckCircle />
                    Validate Dataset
                  </>
                )}
              </button>

              <button
                type="button"
                className="dm-btn dm-btn-success"
                disabled={
                  Boolean(busy) ||
                  !canImport ||
                  !authorized
                }
                onClick={() => processDataset(true)}
              >
                {busy === "import" ? (
                  <>
                    <FaSyncAlt className="dm-spin" />
                    Importing...
                  </>
                ) : (
                  <>
                    <FaDatabase />
                    {datasetFamily === "session_links" ? "Save links" : "Import Dataset"}
                  </>
                )}
              </button>
            </div>
          </fieldset>

          {error && (
            <div
              className="dm-message dm-error"
              role="alert"
            >
              <FaExclamationTriangle />

              <span>{error}</span>
            </div>
          )}

          {success && (
            <div
              className="dm-message dm-success"
              role="status"
            >
              <FaCheckCircle />

              <span>{success}</span>
            </div>
          )}
        </section>

        {report && (
          <section className="dm-card">
            <div className="dm-report-heading">
              <div>
                <h2>
                  {report.applied
                    ? "Import Results"
                    : "Validation Results"}
                </h2>

                <p className="dm-description">
                  Dataset quality and validation summary.
                </p>
              </div>

              <span
                className={`dm-status ${
                  report.applied ||
                  report.ready_for_import
                    ? "dm-status-valid"
                    : "dm-status-review"
                }`}
              >
                {report.applied
                  ? (report.unlinked_records ? "Staged" : "Saved")
                  : report.ready_for_import
                    ? "Ready for Import"
                    : report.already_linked ? "Already linked" : "Review Required"}
              </span>
            </div>

            <div className="dm-stat-grid">
              {statistics.map((stat) => (
                <div
                  key={stat.label}
                  className={`dm-stat dm-stat-${stat.type}`}
                >
                  <span>{stat.label}</span>

                  <h3>{stat.value}</h3>
                </div>
              ))}
            </div>

            <div className="dm-report-note">
              {report.applied
                ? "The import was applied to the connected database."
                : "Preview only - no training records changed."}
            </div>

            {report.suitability && (
              <div className="dm-table-section">
                <h3>Model training screen</h3>
                <TrainingScreen report={report.suitability} />
              </div>
            )}

            {report.unlinked_records > 0 && datasetFamily !== "session_links" && (
              <div className="dm-message dm-warning">
                {report.unlinked_records} records could not
                be linked to verified entities and require
                review.
              </div>
            )}

            {report.issue_summary?.length > 0 && (
              <div className="dm-table-section">
                <h3>Issue Summary</h3>

                <div className="dm-table-wrapper">
                  <table className="dm-table">
                    <thead>
                      <tr>
                        <th>Severity</th>
                        <th>Field</th>
                        <th>Issue</th>
                        <th>Count</th>
                      </tr>
                    </thead>

                    <tbody>
                      {report.issue_summary.map(
                        (issue, index) => (
                          <tr key={index}>
                            <td>
                              <span
                                className={`dm-severity dm-severity-${issue.severity}`}
                              >
                                {issue.severity}
                              </span>
                            </td>

                            <td>{issue.field}</td>

                            <td>{issue.message}</td>

                            <td>{issue.count}</td>
                          </tr>
                        )
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {report.issue_examples?.length > 0 && (
              <div className="dm-table-section">
                <h3>Detailed Validation Issues</h3>

                <p className="dm-description">
                  Showing up to 50 example issues.
                </p>

                <div className="dm-table-wrapper">
                  <table className="dm-table">
                    <thead>
                      <tr>
                        <th>Excel Row</th>
                        <th>Field</th>
                        <th>Description</th>
                        <th>Severity</th>
                      </tr>
                    </thead>

                    <tbody>
                      {report.issue_examples.map(
                        (issue, index) => (
                          <tr key={index}>
                            <td>{issue.row}</td>

                            <td>{issue.field_name}</td>

                            <td>
                              {issue.issue_details}
                            </td>

                            <td>
                              <span
                                className={`dm-severity dm-severity-${issue.severity}`}
                              >
                                {issue.severity}
                              </span>
                            </td>
                          </tr>
                        )
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </section>
        )}

        <BatchQuality busy={Boolean(busy)} />

        <section className="dm-card">
          <h2>Import Guidelines</h2>

          <ul className="dm-guidelines">
            <li>
              Use Excel workbooks in .xlsx format.
            </li>

            <li>
              Preserve the required dataset column names.
            </li>

            <li>
              Ensure trainer and feedback IDs are unique.
            </li>

            <li>
              Validate the dataset before importing it.
            </li>

            <li>
              Resolve all validation errors before import.
            </li>

            <li>
              Upload only data that you are authorized
              to store.
            </li>

            <li>
              Only authenticated administrators can
              validate and import datasets.
            </li>
          </ul>
        </section>
        <ImportHistory busy={Boolean(busy)} />
        </main>
      </div>
    </div>
  );
}

export default DatasetManagement;