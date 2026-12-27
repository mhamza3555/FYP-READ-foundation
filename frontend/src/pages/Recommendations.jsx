import TrainerMatches from "../components/TrainerMatches";
import Sidebar from "../components/Sidebar";
import Navbar from "../components/Navbar";
import "../styles/Recommendations.css";

function Recommendations() {
  return (
    <div className="dashboard">
      <Sidebar />

      <div className="dashboard-content">
        <Navbar />

        <div className="recommendations-page">
          <TrainerMatches />
        </div>
      </div>
    </div>
  );
}

export default Recommendations;
