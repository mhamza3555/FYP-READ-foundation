import { FiActivity, FiHome, FiUser, FiBarChart2, FiMessageCircle, FiLayers, FiDatabase, FiSettings } from "react-icons/fi";

const pages = [
  ["/", "Dashboard", FiHome],
  ["/trainer-profiles", "Trainer Profiles", FiUser],
  ["/analytics", "Analytics", FiBarChart2],
  ["/feedback", "Feedback", FiMessageCircle],
  ["/recommendations", "Recommendations", FiLayers],
  ["/simulation", "Simulation", FiActivity],
  ["/dataset-management", "Dataset Management", FiDatabase, true],
  ["/settings", "Settings", FiSettings, true],
];

export function navigation(admin) {
  return pages.filter(([, , , restricted]) => !restricted || admin);
}
