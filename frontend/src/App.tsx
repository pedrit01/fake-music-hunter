import { NavLink, Route, Routes } from "react-router-dom";

import { ConnectionBanner } from "./components/ConnectionBanner";
import { Icon } from "./components/Icon";
import { useHealth } from "./hooks/useHealth";
import { HistoryPage } from "./pages/HistoryPage";
import { JobPage } from "./pages/JobPage";
import { NewAnalysisPage } from "./pages/NewAnalysisPage";
import { TracklistJobPage } from "./pages/TracklistJobPage";
import { TracklistsPage } from "./pages/TracklistsPage";

export default function App() {
  const health = useHealth();

  return (
    <>
      <ConnectionBanner />
      <header className="header">
        <div className="header-inner">
          <NavLink to="/" className="brand">
            <Icon name="music" /> Fake Music Hunter
            {health.data && <small>v{health.data.version}</small>}
          </NavLink>
          <nav className="nav">
            <NavLink to="/" end>Nuevo análisis</NavLink>
            <NavLink to="/listas">Listas</NavLink>
            <NavLink to="/jobs">Historial</NavLink>
          </nav>
        </div>
      </header>
      <main className="main">
        <Routes>
          <Route path="/" element={<NewAnalysisPage />} />
          <Route path="/jobs" element={<HistoryPage />} />
          <Route path="/jobs/:jobId" element={<JobPage />} />
          <Route path="/listas" element={<TracklistsPage />} />
          <Route path="/listas/:jobId" element={<TracklistJobPage />} />
          <Route path="*" element={<p>Página no encontrada.</p>} />
        </Routes>
      </main>
    </>
  );
}
