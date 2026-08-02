import { useEffect, useState } from "react";

const STORAGE_KEY = "index-copilot:theme";

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
}

// Light is the app's default look regardless of OS preference (see
// index.css) - this only reads a previous explicit choice, never the
// system's prefers-color-scheme, so a visitor on a dark OS still starts on
// the registrar's light palette until they opt into dark themselves.
function initialTheme() {
  return localStorage.getItem(STORAGE_KEY) === "dark" ? "dark" : "light";
}

export default function ThemeToggle() {
  const [theme, setTheme] = useState(initialTheme);

  useEffect(() => {
    applyTheme(theme);
    localStorage.setItem(STORAGE_KEY, theme);
  }, [theme]);

  return (
    <button
      type="button"
      className="theme-toggle"
      onClick={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
      aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
      title={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
    >
      {theme === "light" ? "Dark" : "Light"}
    </button>
  );
}
