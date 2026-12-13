import { FiMoon, FiSun } from "react-icons/fi";
import { usePreference } from "../preferences";

export default function ThemeToggle() {
  const [theme, setTheme] = usePreference("theme");
  const dark = theme === "dark";
  const next = dark ? "light" : "dark";
  const label = "Switch to " + next + " mode";
  return <button type="button" className="icon-btn theme-toggle" title={label} aria-label={label}
    onClick={() => setTheme(next)}>{dark ? <FiSun /> : <FiMoon />}</button>;
}
