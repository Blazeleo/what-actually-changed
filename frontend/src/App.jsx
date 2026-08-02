import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import Overview from "./pages/run/Overview.jsx";
import Changes from "./pages/run/Changes.jsx";
import Applicability from "./pages/run/Applicability.jsx";
import Impact from "./pages/run/Impact.jsx";
import Memo from "./pages/run/Memo.jsx";
import Retrieval from "./pages/Retrieval.jsx";
import Documents from "./pages/Documents.jsx";
import History from "./pages/History.jsx";
import RunLayout from "./components/RunLayout.jsx";
import ThemeToggle from "./components/ThemeToggle.jsx";
import { RunProvider } from "./runContext.jsx";
import { getConfig } from "./api.js";
import "./App.css";

export default function App() {
  // null = not checked yet, true/false = known. Every LLM-backed node
  // already degrades to a deterministic fallback when no key is
  // configured rather than crashing - correct, but that used to be
  // visible only buried in a node's own reasoning text, never as a plain
  // up-front warning that nothing on screen is real AI analysis.
  const [llmConfigured, setLlmConfigured] = useState(null);

  useEffect(() => {
    getConfig()
      .then((c) => setLlmConfigured(c.llm_configured))
      .catch(() => setLlmConfigured(null));
  }, []);

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-brand">
          <div className="app-title">index-copilot</div>
          <div className="app-tagline">Index methodology change copilot · decision support, human sign-off</div>
        </div>
        <nav className="app-nav">
          <NavLink to="/" end>
            Overview
          </NavLink>
          <NavLink to="/run/changes">Run</NavLink>
          <NavLink to="/documents">Documents</NavLink>
          <NavLink to="/history">History</NavLink>
          <NavLink to="/retrieval">Retrieval</NavLink>
        </nav>
        <ThemeToggle />
      </header>

      {/* Lead with what it means for the results; the key/env detail is a fix
          instruction, not the finding. */}
      {llmConfigured === false && (
        <div className="banner banner--neutral llm-config-banner">
          No language model is configured, so applicability, impact mapping and memo drafting
          are falling back to simple keyword rules instead of real analysis. Treat anything
          produced here as a smoke test, not a review.
          <br />
          <span className="muted">
            Set <code>OPENAI_API_KEY</code> in <code>.env</code> and restart the backend.
          </span>
        </div>
      )}

      <main>
        <RunProvider>
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route
              path="/run/changes"
              element={
                <RunLayout>
                  <Changes />
                </RunLayout>
              }
            />
            <Route
              path="/run/applicability"
              element={
                <RunLayout>
                  <Applicability />
                </RunLayout>
              }
            />
            <Route
              path="/run/impact"
              element={
                <RunLayout>
                  <Impact />
                </RunLayout>
              }
            />
            <Route
              path="/run/memo"
              element={
                <RunLayout>
                  <Memo />
                </RunLayout>
              }
            />
            <Route path="/retrieval" element={<Retrieval />} />
            <Route path="/documents" element={<Documents />} />
            <Route path="/history" element={<History />} />
          </Routes>
        </RunProvider>
      </main>
      <footer className="app-footer">
        Built entirely on publicly available documents. Not affiliated with, endorsed by, or
        built using non-public information from FTSE Russell or any index provider.
        Fund names and internal SOPs are fictional.
      </footer>
    </div>
  );
}
