import { HashRouter, Routes, Route } from "react-router-dom";
import Home from "@/pages/Home";
import ModelManager from "@/pages/ModelManager";
import ProjectWorkspace from "@/pages/ProjectWorkspace";
import TranscriptionEditor from "@/pages/TranscriptionEditor";
import OcrEditor from "@/pages/OcrEditor";
import SubtitleExport from "@/pages/SubtitleExport";
import VideoPreview from "@/pages/VideoPreview";
import ExportVideo from "@/pages/ExportVideo";
import BatchQueuePage from "@/pages/BatchQueuePage";

// HashRouter porque en producción la app se carga vía file:// (empaquetada
// por electron-builder), donde un BrowserRouter con rutas normales no
// funciona sin un servidor detrás.
export default function App() {
  return (
    <HashRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/models" element={<ModelManager />} />
        <Route path="/project/:projectId" element={<ProjectWorkspace />} />
        <Route path="/project/:projectId/video/:videoId/transcript" element={<TranscriptionEditor />} />
        <Route path="/project/:projectId/video/:videoId/ocr" element={<OcrEditor />} />
        <Route path="/project/:projectId/video/:videoId/subtitles" element={<SubtitleExport />} />
        <Route path="/project/:projectId/video/:videoId/preview" element={<VideoPreview />} />
        <Route path="/project/:projectId/video/:videoId/export" element={<ExportVideo />} />
        <Route path="/project/:projectId/batch" element={<BatchQueuePage />} />
      </Routes>
    </HashRouter>
  );
}
