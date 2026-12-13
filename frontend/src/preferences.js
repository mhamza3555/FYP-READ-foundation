import { useSyncExternalStore } from "react";

const defaults = { theme: "dark", motion: "on", alerts: "on" };

function load(key) {
  let value;
  try { value = localStorage.getItem("read." + key); } catch { /* Private browsing */ }
  document.documentElement.dataset[key] = value || defaults[key];
}
Object.keys(defaults).forEach(load);
window.addEventListener("storage", () => {
  Object.keys(defaults).forEach(load);
  window.dispatchEvent(new Event("preferences"));
});

function subscribe(callback) {
  window.addEventListener("preferences", callback);
  return () => window.removeEventListener("preferences", callback);
}

export function usePreference(key) {
  const value = useSyncExternalStore(subscribe, () => document.documentElement.dataset[key]);
  return [value, next => {
    document.documentElement.dataset[key] = next;
    try { localStorage.setItem("read." + key, next); } catch { /* Session only */ }
    window.dispatchEvent(new Event("preferences"));
  }];
}
