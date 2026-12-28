
import { useEffect, useMemo, useState } from "react";
import Sidebar from "../components/Sidebar";
import Navbar from "../components/Navbar";
import {
  FaStar,
  FaUsers,
  FaBookOpen,
  FaChartLine,
  FaAward,
  FaSearch,
  FaGraduationCap,
} from "react-icons/fa";
import "../styles/TrainerProfiles.css";

const API_BASE = "";
const PAGE_SIZE = 8;

function formatNumber(value, digits = 1) {
  if (value === null || value === undefined || value === "") {
    return "N/A";
  }

  const number = Number(value);
  return Number.isFinite(number) ? number.toFixed(digits) : "N/A";
}

function formatRating(value) {
  const result = formatNumber(value);
  return result === "N/A" ? result : `${result} / 5`;
}

function getTrainerId(trainer) {
  return String(
    trainer.display_id ??
    trainer.Trainer_ID ??
    trainer.trainer_id ??
    trainer.id ??
    ""
  );
}

function getTrainerName(trainer) {
  return (
    trainer.Trainer_Name ??
    trainer.trainer_name ??
    trainer.name ??
    getTrainerId(trainer) ??
    "Unnamed trainer"
  );
}

function getTrainerGain(trainer) {
  const fields = [
    trainer.Average_Pre_Post_Gain_Percentage_Points,
    trainer.average_pre_post_gain_percentage_points,
    trainer.average_learning_gain,
    trainer.learning_gain,
    trainer.gain,
  ];

  const value = fields.find(
    (item) =>
      item !== null &&
      item !== undefined &&
      item !== "" &&
      Number.isFinite(Number(item))
  );

  return value === undefined ? null : Number(value);
}

function LearningGainChart({ trainers, onSelect }) {
  const chartData = useMemo(
    () =>
      trainers
        .map((trainer) => ({
          id: getTrainerId(trainer),
          name: getTrainerName(trainer),
          gain: getTrainerGain(trainer),
        }))
        .filter(
          (item) =>
            item.gain !== null && Number.isFinite(item.gain)
        )
        .sort((a, b) => b.gain - a.gain)
        .slice(0, 10),
    [trainers]
  );

  if (chartData.length === 0) {
    return (
      <div className="learning-chart-empty">
        <FaChartLine aria-hidden="true" />
        <strong>No learning-gain data available</strong>
        <p>
          No numeric learning-gain values were found in the
          currently filtered trainer records.
        </p>
      </div>
    );
  }

  const low = Math.min(0, ...chartData.map(t => t.gain));
  const range = Math.max(0, chartData[0].gain) - low || 1;
  return <ol className="gain-ranking" aria-label="Average learning gain in percentage points">
    {chartData.map(({ id, name, gain }) => (
      <li key={id}>
        <button type="button" onClick={() => onSelect(id)} aria-label={`Open ${name}, ${id}, ${gain} percentage points`}>
          <span className="gain-track" aria-hidden="true">
            <i style={{
              bottom: (Math.min(0, gain) - low) * 100 / range + "%",
              height: Math.abs(gain) * 100 / range + "%",
              background: gain < 0 ? "var(--negative)" : "var(--teal)",
            }}>
              <strong className={gain < 0 ? "below" : ""}>{gain.toFixed(2)}</strong>
            </i>
          </span>
          <b>{name}</b>
        </button>
      </li>
    ))}
  </ol>;
}

function TrainerProfiles() {
  const [trainers, setTrainers] = useState([]);
  const [summary, setSummary] = useState(null);
  const [selectedTrainerId, setSelectedTrainerId] = useState("");
  const [search, setSearch] = useState("");
  const [regionFilter, setRegionFilter] = useState("");
  const [districtFilter, setDistrictFilter] = useState("");
  const [specializationFilter, setSpecializationFilter] = useState("");
  const [currentPage, setCurrentPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();

    async function loadData() {
      setLoading(true);
      setError("");

      try {
        const [recordsResponse, summaryResponse] =
          await Promise.all([
            fetch(`${API_BASE}/api/trainers?limit=500`, {
              signal: controller.signal,
            }),
            fetch(`${API_BASE}/api/trainers/summary`, {
              signal: controller.signal,
            }),
          ]);

        if (!recordsResponse.ok) {
          throw new Error(
            `Trainer API returned HTTP ${recordsResponse.status}.`
          );
        }

        if (!summaryResponse.ok) {
          throw new Error(
            `Trainer summary returned HTTP ${summaryResponse.status}.`
          );
        }

        const recordsJson = await recordsResponse.json();
        const summaryJson = await summaryResponse.json();

        const records = Array.isArray(recordsJson)
          ? recordsJson
          : Array.isArray(recordsJson.trainers)
            ? recordsJson.trainers
            : Array.isArray(recordsJson.records)
              ? recordsJson.records
              : Array.isArray(recordsJson.data)
                ? recordsJson.data
                : [];

        while (records.length < recordsJson.total) {
          const next = await fetch(
            API_BASE + "/api/trainers?limit=500&offset=" + records.length,
            { signal: controller.signal }
          );
          if (!next.ok) throw new Error("Could not load all trainers.");
          const page = await next.json();
          if (!page.trainers?.length) throw new Error("Trainer list changed. Refresh to try again.");
          records.push(...page.trainers);
        }
        setTrainers(records);
        setSummary(summaryJson);

        setSelectedTrainerId((currentId) => {
          if (
            records.some(
              (trainer) => getTrainerId(trainer) === currentId
            )
          ) {
            return currentId;
          }

          return records.length
            ? getTrainerId(records[0])
            : "";
        });

        if (records.length === 0) {
          setError(
            "The trainer API returned no records in a recognized format."
          );
        }
      } catch (err) {
        if (err.name !== "AbortError") {
          setError(
            err.message ||
              "Could not load trainer data. Check that the backend is running."
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    loadData();

    return () => controller.abort();
  }, []);

  const regions = useMemo(
    () =>
      [
        ...new Set(
          trainers.map((trainer) => trainer.Region).filter(Boolean)
        ),
      ].sort(),
    [trainers]
  );

  const districts = useMemo(
    () =>
      [
        ...new Set(
          trainers
            .filter(
              (trainer) =>
                !regionFilter || trainer.Region === regionFilter
            )
            .map((trainer) => trainer.District)
            .filter(Boolean)
        ),
      ].sort(),
    [trainers, regionFilter]
  );

  const specializations = useMemo(
    () =>
      [
        ...new Set(
          trainers.flatMap((trainer) =>
            [
              trainer.Primary_Specialization,
              trainer.Secondary_Specialization,
            ].filter(Boolean)
          )
        ),
      ].sort(),
    [trainers]
  );

  const filteredTrainers = useMemo(() => {
    const query = search.trim().toLowerCase();

    return trainers.filter((trainer) => {
      const searchable = [
        getTrainerId(trainer),
        getTrainerName(trainer),
        trainer.Primary_Specialization,
        trainer.Secondary_Specialization,
        trainer.Highest_Qualification,
        trainer.Region,
        trainer.District,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();

      return (
        (!query || searchable.includes(query)) &&
        (!regionFilter || trainer.Region === regionFilter) &&
        (!districtFilter || trainer.District === districtFilter) &&
        (!specializationFilter ||
          trainer.Primary_Specialization === specializationFilter ||
          trainer.Secondary_Specialization === specializationFilter)
      );
    });
  }, [
    trainers,
    search,
    regionFilter,
    districtFilter,
    specializationFilter,
  ]);

  const totalPages = Math.max(
    1,
    Math.ceil(filteredTrainers.length / PAGE_SIZE)
  );

  const paginatedTrainers = useMemo(() => {
    const startIndex = (currentPage - 1) * PAGE_SIZE;

    return filteredTrainers.slice(
      startIndex,
      startIndex + PAGE_SIZE
    );
  }, [filteredTrainers, currentPage]);

  const selectedTrainer = useMemo(
    () =>
      filteredTrainers.find(
        (trainer) =>
          getTrainerId(trainer) === selectedTrainerId
      ) ?? filteredTrainers[0] ?? null,
    [filteredTrainers, selectedTrainerId]
  );

  const clearFilters = () => {
    setSearch("");
    setRegionFilter("");
    setDistrictFilter("");
    setSpecializationFilter("");
    setCurrentPage(1);
  };

  return (
    <div className="dashboard">
      <Sidebar />

      <div className="dashboard-content">
        <Navbar />

        <main className="trainer-page">
          <section className="trainer-header">
            <div>
              <span className="page-label">
                TRAINER INTELLIGENCE
              </span>
              <h1>Trainer Profiles</h1>
              <p>
                Explore trainer qualifications, experience,
                training activity, and recorded performance metrics.
              </p>
            </div>

            <div className="trainer-search-wrapper">
              <FaSearch aria-hidden="true" />
              <input
                type="search"
                className="search-trainer"
                placeholder="Search trainers..."
                value={search}
                onChange={(event) => { setSearch(event.target.value); setCurrentPage(1); }}
                aria-label="Search trainers"
              />
            </div>
          </section>

          {loading && (
            <div className="trainer-panel" role="status">
              Loading trainer records...
            </div>
          )}

          {!loading && error && (
            <div className="trainer-panel" role="alert">
              <h3>Unable to load trainer profiles</h3>
              <p>{error}</p>
              <button
                type="button"
                className="trainer-reset-button"
                onClick={() => window.location.reload()}
              >
                Retry
              </button>
            </div>
          )}

          {!loading && !error && (
            <>
              <div className="trainer-data-notice">
                <strong>Dataset-based metrics</strong>
                <p>
                  Figures are recorded in the supplied trainer dataset
                  and have not been independently verified.
                </p>
              </div>

              <section className="trainer-summary-grid">
                <div className="trainer-panel trainer-summary-card">
                  <FaUsers aria-hidden="true" />
                  <span>Total trainer records</span>
                  <strong>
                    {summary?.total_records ?? trainers.length}
                  </strong>
                </div>

                <div className="trainer-panel trainer-summary-card">
                  <FaGraduationCap aria-hidden="true" />
                  <span>Average experience</span>
                  <strong>
                    {formatNumber(summary?.average_experience_years)} years
                  </strong>
                </div>

                <div className="trainer-panel trainer-summary-card">
                  <FaBookOpen aria-hidden="true" />
                  <span>Average sessions delivered</span>
                  <strong>
                    {formatNumber(summary?.average_sessions_delivered)}
                  </strong>
                </div>

                <div className="trainer-panel trainer-summary-card">
                  <FaStar aria-hidden="true" />
                  <span>Recorded average rating</span>
                  <strong>
                    {formatRating(summary?.average_feedback_rating)}
                  </strong>
                </div>
              </section>

              <section className="trainer-panel trainer-filter-panel">
                <div className="panel-header">
                  <div>
                    <h3>Find a trainer</h3>
                    <p>
                      Filter records by region, district, or specialization.
                    </p>
                  </div>

                  <button
                    type="button"
                    className="trainer-reset-button"
                    onClick={clearFilters}
                  >
                    Clear filters
                  </button>
                </div>

                <div className="trainer-filter-grid">
                  <label>
                    Region
                    <select
                      value={regionFilter}
                      onChange={(event) => {
                        setRegionFilter(event.target.value);
                        setCurrentPage(1);
                        setDistrictFilter("");
                      }}
                    >
                      <option value="">All regions</option>
                      {regions.map((region) => (
                        <option key={region} value={region}>
                          {region}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label>
                    District
                    <select
                      value={districtFilter}
                      onChange={(event) => { setDistrictFilter(event.target.value); setCurrentPage(1); }}
                    >
                      <option value="">All districts</option>
                      {districts.map((district) => (
                        <option key={district} value={district}>
                          {district}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label>
                    Specialization
                    <select
                      value={specializationFilter}
                      onChange={(event) => { setSpecializationFilter(event.target.value); setCurrentPage(1); }}
                    >
                      <option value="">All specializations</option>
                      {specializations.map((item) => (
                        <option key={item} value={item}>
                          {item}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>

                <p className="trainer-result-count">
                  Showing {filteredTrainers.length} of {trainers.length} trainer records
                </p>
              </section>

              <section className="trainer-dashboard-grid">
                <div className="trainer-panel trainer-list-panel">
                  <div className="panel-header">
                    <div>
                      <h3>Trainer directory</h3>
                      <p>Select a trainer to view their profile.</p>
                    </div>
                  </div>

                  <div className="trainer-search-wrapper">
                    <FaSearch aria-hidden="true" />
                    <input
                      type="search"
                      className="search-trainer"
                      placeholder="Search by name or trainer ID"
                      value={search}
                      onChange={(event) => { setSearch(event.target.value); setCurrentPage(1); }}
                      aria-label="Search trainer directory"
                    />
                  </div>

                  {paginatedTrainers.length === 0 ? (
                    <p>No trainers match your filters.</p>
                  ) : (
                    <div className="ranking-list">
                      {paginatedTrainers.map((trainer, index) => {
                        const id = getTrainerId(trainer);
                        const isSelected = selectedTrainer && id === getTrainerId(selectedTrainer);
                        const gain = getTrainerGain(trainer);

                        return (
                          <button
                            type="button"
                            key={id || index}
                            className={`ranking-row trainer-select-row ${
                              isSelected ? "selected" : ""
                            }`}
                            onClick={() => setSelectedTrainerId(id)}
                            aria-pressed={isSelected}
                          >
                            <span className="rank-avatar">
                              {getTrainerName(trainer)
                                .charAt(0)
                                .toUpperCase()}
                            </span>

                            <span className="trainer-name">
                              <strong>{getTrainerName(trainer)}</strong>
                              <span>
                                {trainer.Primary_Specialization || "Not recorded"}
                              </span>
                              <span>ID: {id || "N/A"}</span>
                            </span>

                            <span className="rank-score">
                              <strong>{formatNumber(gain)}</strong>
                              <span>Gain (points)</span>
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  )}

                  {filteredTrainers.length > 0 && (
                    <div className="trainer-pagination">
                      <span>
                        Page {currentPage} of {totalPages}
                      </span>

                      <div className="trainer-pagination-actions">
                        <button
                          type="button"
                          className="trainer-reset-button"
                          disabled={currentPage === 1}
                          onClick={() =>
                            setCurrentPage((page) => Math.max(1, page - 1))
                          }
                        >
                          Previous
                        </button>

                        <button
                          type="button"
                          className="trainer-reset-button"
                          disabled={currentPage === totalPages}
                          onClick={() =>
                            setCurrentPage((page) =>
                              Math.min(totalPages, page + 1)
                            )
                          }
                        >
                          Next
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                <div key={selectedTrainer && getTrainerId(selectedTrainer)} tabIndex={-1} className="trainer-panel selected-trainer-panel">
                  {!selectedTrainer ? (
                    <p>Select a trainer to view their profile.</p>
                  ) : (
                    <>
                      <div className="profile-main">
                        <div className="large-avatar">
                          {getTrainerName(selectedTrainer)
                            .charAt(0)
                            .toUpperCase()}
                        </div>

                        <div>
                          <span className="profile-label">
                            TRAINER PROFILE
                          </span>
                          <h2>{getTrainerName(selectedTrainer)}</h2>
                          <p>{getTrainerId(selectedTrainer)}</p>
                          <p>
                            {selectedTrainer.District || "District not recorded"}
                            {selectedTrainer.Region
                              ? ` · ${selectedTrainer.Region}`
                              : ""}
                          </p>

                          <div className="rating-row">
                            <FaStar aria-hidden="true" />
                            <strong>
                              {formatRating(
                                selectedTrainer.Average_Feedback_Rating_Out_of_5
                              )}
                            </strong>
                            <span>Recorded rating</span>
                          </div>
                        </div>
                      </div>

                      <div className="profile-stats">
                        <div>
                          <FaBookOpen aria-hidden="true" />
                          <span>Sessions delivered</span>
                          <strong>
                            {formatNumber(
                              selectedTrainer.Training_Sessions_Delivered,
                              0
                            )}
                          </strong>
                        </div>

                        <div>
                          <FaChartLine aria-hidden="true" />
                          <span>Learning gain</span>
                          <strong>
                            {formatNumber(getTrainerGain(selectedTrainer))} points
                          </strong>
                        </div>

                        <div>
                          <FaUsers aria-hidden="true" />
                          <span>Attendance rate</span>
                          <strong>
                            {formatNumber(
                              selectedTrainer.Average_Attendance_Rate_Percent
                            )}%
                          </strong>
                        </div>

                        <div>
                          <FaAward aria-hidden="true" />
                          <span>Experience</span>
                          <strong>
                            {formatNumber(
                              selectedTrainer.Years_of_Experience,
                              0
                            )} years
                          </strong>
                        </div>
                      </div>

                      <div className="statistics-list">
                        <div className="stat-row">
                          <span>Highest qualification</span>
                          <strong>
                            {selectedTrainer.Highest_Qualification || "N/A"}
                          </strong>
                        </div>

                        <div className="stat-row">
                          <span>Primary specialization</span>
                          <strong>
                            {selectedTrainer.Primary_Specialization || "N/A"}
                          </strong>
                        </div>

                        <div className="stat-row">
                          <span>Secondary specialization</span>
                          <strong>
                            {selectedTrainer.Secondary_Specialization || "N/A"}
                          </strong>
                        </div>

                        <div className="stat-row">
                          <span>Region</span>
                          <strong>{selectedTrainer.Region || "N/A"}</strong>
                        </div>

                        <div className="stat-row">
                          <span>District</span>
                          <strong>{selectedTrainer.District || "N/A"}</strong>
                        </div>
                      </div>
                    </>
                  )}
                </div>
              </section>

              <section className="trainer-panel trainer-learning-chart">
                <div className="panel-header">
                  <div>
                    <h3>Recorded learning gain</h3>
                    <p>
                      Top trainers by average gain in percentage points. Select a bar to view the trainer’s profile.
                    </p>
                  </div>
                </div>

                <LearningGainChart trainers={filteredTrainers} onSelect={id => {
                  const index = filteredTrainers.findIndex(t => getTrainerId(t) === id);
                  if (index < 0) return;
                  setSelectedTrainerId(id);
                  setCurrentPage(Math.floor(index / PAGE_SIZE) + 1);
                  requestAnimationFrame(() => {
                    const panel = document.querySelector(".selected-trainer-panel");
                    panel?.focus({ preventScroll: true });
                    panel?.scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
                  });
                }} />
              </section>
            </>
          )}
        </main>
      </div>
    </div>
  );
}

export default TrainerProfiles;
