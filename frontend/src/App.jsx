import { NavLink, Route, Routes } from "react-router-dom";
import NewRun from "./pages/NewRun.jsx";
import Documents from "./pages/Documents.jsx";
import History from "./pages/History.jsx";
import "./App.css";

export default function App() {
  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-title">index-copilot</div>
        <nav className="app-nav">
          <NavLink to="/" end>
            New Run
          </NavLink>
          <NavLink to="/documents">Documents</NavLink>
          <NavLink to="/history">History</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<NewRun />} />
          <Route path="/documents" element={<Documents />} />
          <Route path="/history" element={<History />} />
        </Routes>
      </main>
    </div>
  );
}
