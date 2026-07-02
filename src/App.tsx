import { HashRouter, Routes, Route } from "react-router-dom";
import Home from "@/pages/Home";
import ProjectWorkspace from "@/pages/ProjectWorkspace";
import TranscriptionEditor from "@/pages/TranscriptionEditor";

// HashRouter porque en producción la app se carga vía file:// (empaquetada
// por electron-builder), donde un BrowserRouter con rutas normales no
// funciona sin un servidor detrás.
export default function App() {
  return (
    <HashRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/project/:projectId" element={<ProjectWorkspace />} />
        <Route path="/project/:projectId/video/:videoId/transcript" element={<TranscriptionEditor />} />
      </Routes>
    </HashRouter>
  );
}
