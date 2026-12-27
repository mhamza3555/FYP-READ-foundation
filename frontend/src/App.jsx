import "./App.css";

import {
  Routes,
  Route,
  Navigate,
  Outlet,
} from "react-router-dom";

import { AuthProvider } from "./context/AuthProvider";
import { useAuth } from "./context/AuthContext";

import Login from "./pages/Login";
import Simulation from './pages/Simulation';
import Dashboard from "./pages/Dashboard";
import TrainerProfiles from "./pages/TrainerProfiles";
import Analytics from "./pages/Analytics";
import Feedback from "./pages/Feedback";
import Recommendations from "./pages/Recommendations";
import Settings from "./pages/Settings";
import DatasetManagement from "./pages/DatasetManagement";

function ProtectedRoute() {
  const {
    user,
    loading,
    sessionError,
    refreshSession,
  } = useAuth();

  if (loading) {
    return (
      <div className="login-loading">
        Checking your session...
      </div>
    );
  }

  if (sessionError) {
    return (
      <div className="login-loading">
        <div style={{ textAlign: "center" }}>
          <p>{sessionError}</p>

          <button onClick={refreshSession}>
            Try Again
          </button>
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return <Outlet />;
}

function AdminRoute() {
  const { isAdmin } = useAuth();

  if (!isAdmin) {
    return <Navigate to="/" replace />;
  }

  return <Outlet />;
}

function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<Login />} />

        <Route element={<ProtectedRoute />}>
          <Route path="/simulation" element={<Simulation />} />
          <Route path="/" element={<Dashboard />} />

          <Route
            path="/trainer-profiles"
            element={<TrainerProfiles />}
          />

          <Route
            path="/analytics"
            element={<Analytics />}
          />

          <Route
            path="/feedback"
            element={<Feedback />}
          />

          <Route
            path="/recommendations"
            element={<Recommendations />}
          />

          <Route element={<AdminRoute />}>
            <Route
              path="/dataset-management"
              element={<DatasetManagement />}
            />

            <Route
              path="/settings"
              element={<Settings />}
            />
          </Route>
        </Route>

        <Route
          path="*"
          element={<Navigate to="/" replace />}
        />
      </Routes>
    </AuthProvider>
  );
}

export default App;
