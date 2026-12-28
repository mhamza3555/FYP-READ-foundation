import DistrictGuidance from "../components/DistrictGuidance";
import { lazy, Suspense, useState, useEffect } from "react";

import LearningGain from "../components/LearningGain";
import Sidebar from "../components/Sidebar";
import Navbar from "../components/Navbar";

const PerformanceChart = lazy(() => import("../components/PerformanceChart"));
const DepartmentPieChart = lazy(() => import("../components/DepartmentPieChart"));

import {
  FaCheckCircle,
  FaUsers,
  FaChartLine,
  FaLightbulb,
} from "react-icons/fa";

import "../styles/Analytics.css";

const API_BASE_URL = "";

function Analytics() {
  const [learningData, setLearningData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;

    async function fetchAnalytics() {
      try {
        setLoading(true);
        setError("");

        const response = await fetch(
          API_BASE_URL + "/api/read-foundation/learning-gain"
        );
        if (!response.ok) throw new Error("Unable to load analytics.");
        const readFoundationData = await response.json();
        if (!cancelled) setLearningData(readFoundationData);
      } catch {
        if (!cancelled) {
          setError(
            "Unable to load analytics. Please check that the backend is running."
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    fetchAnalytics();

    return () => {
      cancelled = true;
    };
  }, []);

  const improvedPercentage =
    learningData && learningData.total_participants > 0
      ? (
          (learningData.participants_improved /
            learningData.total_participants) *
          100
        ).toFixed(1)
      : null;

  return (
    <div className="dashboard">
      <Sidebar />

      <div className="dashboard-content">
        <Navbar />

        <main className="analytics-page">
          {/* HEADER */}

          <section className="analytics-header">
            <div>
              <span className="analytics-eyebrow">
                AJK WORKSHOPS
              </span>

              <h1>Training Analytics</h1>

              <p>
                Explore training outcomes, participant improvement,
                district learning gains, and feedback-related analytics.
              </p>
            </div>

            <div className="analytics-status">
              <FaCheckCircle />
              <span>
                {loading
                  ? "Loading analytics"
                  : error
                    ? "Analytics unavailable"
                    : "Analytics loaded"}
              </span>
            </div>
          </section>

          {error && (
            <p className="analytics-error" role="alert">
              {error}
            </p>
          )}

          {/* KPI CARDS */}

          <section className="kpi-section">
            <div className="kpi-card">
              <div className="kpi-top">
                <div className="kpi-icon">
                  <FaUsers />
                </div>
                <span className="kpi-change">Dataset</span>
              </div>

              <h2>
                {loading
                  ? "..."
                  : learningData?.total_participants ?? "N/A"}
              </h2>

              <p>Workshop visits</p>

              <span className="kpi-description">
                AJK workshop training records
              </span>
            </div>

            <div className="kpi-card">
              <div className="kpi-top">
                <div className="kpi-icon">
                  <FaChartLine />
                </div>
                <span className="kpi-change">Learning</span>
              </div>

              <h2>
                {loading
                  ? "..."
                  : learningData
                    ? `${learningData.average_learning_gain} points`
                    : "N/A"}
              </h2>

              <p>Average Learning Gain</p>

              <span className="kpi-description">
                Average post-test minus pre-test score
              </span>
            </div>

            <div className="kpi-card">
              <div className="kpi-top">
                <div className="kpi-icon">
                  <FaCheckCircle />
                </div>
                <span className="kpi-change">Assessment</span>
              </div>

              <h2>
                {loading
                  ? "..."
                  : learningData?.average_posttest ?? "N/A"}
              </h2>

              <p>Average Post-Test</p>

              <span className="kpi-description">
                Average assessment score
              </span>
            </div>

            <div className="kpi-card">
              <div className="kpi-top">
                <div className="kpi-icon">
                  <FaUsers />
                </div>
                <span className="kpi-change">Outcome</span>
              </div>

              <h2>
                {loading
                  ? "..."
                  : improvedPercentage !== null
                    ? `${improvedPercentage}%`
                    : "N/A"}
              </h2>

              <p>Improved assessments</p>

              <span className="kpi-description">
                Participants whose post-test score increased
              </span>
            </div>
          </section>

          {/* LEARNING OUTCOMES */}

          <section className="analytics-section-title">
            <div>
              <h2>Learning Outcomes</h2>
              <p>
                Pre-assessment and post-assessment results from
                AJK workshop training.
              </p>
            </div>
          </section>

          <section className="charts-grid">
            <div className="chart-panel">
              <div className="chart-panel-header">
                <div>
                  <h3>Average Pre-Test</h3>
                  <p>Starting assessment performance</p>
                </div>
              </div>

              <div style={{ padding: "20px" }}>
                <h2>
                  {loading
                    ? "..."
                    : learningData?.average_pretest ?? "N/A"}
                </h2>

                <p>Average pre-assessment score</p>
              </div>
            </div>

            <div className="chart-panel">
              <div className="chart-panel-header">
                <div>
                  <h3>Participant Outcomes</h3>
                  <p>Changes between pre-test and post-test</p>
                </div>
              </div>

              <div style={{ padding: "20px" }}>
                <p>
                  Improved:{" "}
                  <strong>
                    {loading
                      ? "..."
                      : learningData?.participants_improved ?? "N/A"}
                  </strong>
                </p>

                <p>
                  Unchanged:{" "}
                  <strong>
                    {loading
                      ? "..."
                      : learningData?.participants_unchanged ?? "N/A"}
                  </strong>
                </p>

                <p>
                  Decreased:{" "}
                  <strong>
                    {loading
                      ? "..."
                      : learningData?.participants_decreased ?? "N/A"}
                  </strong>
                </p>
              </div>
            </div>
          </section>

          <LearningGain />
          <DistrictGuidance />

          {/* LEARNING GAIN BY DISTRICT */}

          <section className="analytics-section-title secondary-title">
            <div>
              <h2>District Learning Gain</h2>
              <p>
                Average learning improvement across AJK workshop
                districts.
              </p>
            </div>
          </section>

          <section className="district-learning-section">
            <div className="chart-panel district-learning-panel">
              <div className="chart-panel-header">
                <div>
                  <h3>District Learning Gain Comparison</h3>
                  <p>
                    Average improvement in assessment scores by district.
                  </p>
                </div>
              </div>

              <Suspense fallback={<p>Loading chart…</p>}><PerformanceChart /></Suspense>
            </div>
          </section>

          {/* FEEDBACK AND TRAINING INSIGHTS */}

          <section className="analytics-section-title secondary-title">
            <div>
              <h2>Feedback Analytics</h2>
              <p>
                Review the participant feedback distribution
                and training outcomes.
              </p>
            </div>
          </section>

          <section className="charts-grid">
            <div className="chart-panel">
              <div className="chart-panel-header">
                <div>
                  <h3>Feedback Rating Distribution</h3>
                  <p>
                    Distribution of AJK feedback responses
                  </p>
                </div>
              </div>

              <Suspense fallback={<p>Loading chart…</p>}><DepartmentPieChart /></Suspense>
            </div>

            <div className="chart-panel outcome-panel">
              <div className="chart-panel-header">
                <div>
                  <h3>Participant improvement</h3>
                  <p>Pre-test and post-test results</p>
                </div>
              </div>
              {loading ? <p>Loading results…</p> : improvedPercentage === null ?
                <p>No assessment results available.</p> : <>
                <div className="outcome-rate">
                  <strong>{improvedPercentage}%</strong>
                  <span>scored higher after training</span>
                </div>
                <progress aria-label="Assessments showing improvement" max="100" value={improvedPercentage} />
                <p>{learningData.participants_improved.toLocaleString("en-US")} of {learningData.total_participants.toLocaleString("en-US")} assessments showed improvement.</p>
                <div className="outcome-counts">
                  <div>Unchanged<strong>{learningData.participants_unchanged.toLocaleString("en-US")}</strong></div>
                  <div>Decreased<strong>{learningData.participants_decreased.toLocaleString("en-US")}</strong></div>
                </div>
                <div className="outcome-tip"><FaLightbulb aria-hidden="true" />
                  <p>Review unchanged or lower scores to identify where participants may need more support.</p>
                </div>
              </>}
            </div>
          </section>
        </main>
      </div>
    </div>
  );
}

export default Analytics;