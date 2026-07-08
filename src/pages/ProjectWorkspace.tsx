import { useCallback, useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { ArrowLeft, Archive, AlertTriangle, Layers } from "lucide-react";
import { useProjectStore } from "@/store/projectStore";
import { api, VideoInfo } from "@/utils/api";
import VideoDropzone from "@/components/VideoDropzone";
import VideoCard from "@/components/VideoCard";

export default function ProjectWorkspace() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();
  const { activeProject, openProject } = useProjectStore();
  const [backupMsg, setBackupMsg] = useState<string | null>(null);
  const [videos, setVideos] = useState<VideoInfo[]>([]);
  const [ffmpegAvailable, setFfmpegAvailable] = useState<boolean | null>(null);
  const [downloadedSpeechModels, setDownloadedSpeechModels] = useState<string[]>([]);
  const [downloadedTranslationModels, setDownloadedTranslationModels] = useState<string[]>([]);
  const [downloadedOcrModels, setDownloadedOcrModels] = useState<string[]>([]);

  useEffect(() => {
    if (projectId && activeProject?.project_id !== projectId) {
      openProject(projectId).catch(() => navigate("/"));
    }
  }, [projectId, activeProject, openProject, navigate]);

  const loadVideos = useCallback(async () => {
    if (!projectId) return;
    try {
      const { videos } = await api.listVideos(projectId);
      setVideos(videos);
    } catch (err) {
      console.error(err);
    }
  }, [projectId]);

  const loadDownloadedModels = useCallback(async () => {
    try {
      const { engines: speechEngines } = await api.listEngines("speech");
      const sizes = speechEngines
        .filter((e) => e.status === "ready" || e.status === "loaded")
        .map((e) => e.engine_id.replace("faster-whisper-", ""));
      setDownloadedSpeechModels(sizes);

      const { engines: translationEngines } = await api.listEngines("translation");
      const ids = translationEngines
        .filter((e) => e.status === "ready" || e.status === "loaded")
        .map((e) => e.engine_id);
      setDownloadedTranslationModels(ids);

      const { engines: ocrEngines } = await api.listEngines("ocr");
      const ocrIds = ocrEngines
        .filter((e) => e.status === "ready" || e.status === "loaded")
        .map((e) => e.engine_id);
      setDownloadedOcrModels(ocrIds);
    } catch (err) {
      console.error(err);
    }
  }, []);

  useEffect(() => {
    loadVideos();
    loadDownloadedModels();
  }, [loadVideos, loadDownloadedModels]);

  useEffect(() => {
    api.health().then((h) => setFfmpegAvailable(h.ffmpeg_available)).catch(() => setFfmpegAvailable(null));
  }, []);

  async function handleBackup() {
    if (!projectId) return;
    setBackupMsg("Creando backup...");
    try {
      const res = await api.createBackup(projectId);
      setBackupMsg(`Backup creado: ${res.backup_file}`);
    } catch {
      setBackupMsg("Error creando el backup.");
    }
  }

  async function handleDeleteVideo(videoId: number) {
    if (!projectId) return;
    if (!confirm("¿Quitar este video del proyecto? El archivo original no se borra de tu disco.")) return;
    await api.deleteVideo(projectId, videoId);
    loadVideos();
  }

  if (!activeProject) {
    return (
      <div className="min-h-screen bg-surface flex items-center justify-center text-slate-500 text-sm">
        Cargando proyecto...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-surface px-8 py-10">
      <header className="flex items-center justify-between mb-8">
        <div className="flex items-center gap-4">
          <button
            onClick={() => navigate("/")}
            className="text-slate-400 hover:text-slate-200 transition-colors"
          >
            <ArrowLeft size={20} />
          </button>
          <div>
            <h1 className="text-lg font-semibold text-slate-100">{activeProject.name}</h1>
            <p className="text-xs text-slate-500">
              Creado {new Date(activeProject.created_at).toLocaleDateString()} · ID: {activeProject.project_id}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => navigate(`/project/${projectId}/batch`)}
            className="flex items-center gap-2 rounded-lg border border-surface-border bg-surface-raised px-3 py-2 text-sm text-slate-300 hover:border-accent/50 transition-colors"
          >
            <Layers size={15} />
            Procesamiento por lotes
          </button>
          <button
            onClick={handleBackup}
            className="flex items-center gap-2 rounded-lg border border-surface-border bg-surface-raised px-3 py-2 text-sm text-slate-300 hover:border-accent/50 transition-colors"
          >
            <Archive size={15} />
            Crear backup
          </button>
        </div>
      </header>

      {backupMsg && (
        <div className="mb-6 rounded-lg border border-accent/30 bg-accent/10 px-4 py-2 text-sm text-slate-200">
          {backupMsg}
        </div>
      )}

      {ffmpegAvailable === false && (
        <div className="mb-6 flex items-start gap-2 rounded-lg border border-amber-900/50 bg-amber-950/30 px-4 py-3 text-sm text-amber-300">
          <AlertTriangle size={16} className="mt-0.5 shrink-0" />
          <div>
            FFmpeg no está instalado o no se encuentra en el PATH. La importación de
            videos no funcionará hasta que lo instales. En Windows:{" "}
            <code className="bg-black/30 px-1 rounded">winget install ffmpeg</code>, luego
            reinicia la terminal y vuelve a iniciar SubForge.
          </div>
        </div>
      )}

      {downloadedSpeechModels.length === 0 && (
        <div className="mb-6 flex items-start gap-2 rounded-lg border border-amber-900/50 bg-amber-950/30 px-4 py-3 text-sm text-amber-300">
          <AlertTriangle size={16} className="mt-0.5 shrink-0" />
          <div>
            Todavía no descargaste ningún modelo de voz. Vuelve a Home y descarga uno
            (por ejemplo "small") en la sección de motores de IA antes de poder transcribir.
          </div>
        </div>
      )}

      <section className="mb-4">
        <h2 className="text-sm font-semibold text-slate-200 mb-3">Importar video</h2>
        {projectId && <VideoDropzone projectId={projectId} onImported={loadVideos} />}
      </section>

      <section>
        <h2 className="text-sm font-semibold text-slate-200 mb-3">
          Videos del proyecto {videos.length > 0 && <span className="text-slate-500">({videos.length})</span>}
        </h2>

        {videos.length === 0 ? (
          <div className="rounded-xl border border-dashed border-surface-border bg-surface-raised/50 p-10 text-center">
            <p className="text-sm text-slate-500">
              Todavía no has importado ningún video a este proyecto.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
            {projectId &&
              videos.map((video) => (
                <VideoCard
                  key={video.id}
                  projectId={projectId}
                  video={video}
                  downloadedSpeechModels={downloadedSpeechModels}
                  downloadedTranslationModels={downloadedTranslationModels}
                  downloadedOcrModels={downloadedOcrModels}
                  onDelete={handleDeleteVideo}
                  onUpdated={() => {
                    loadVideos();
                    loadDownloadedModels();
                  }}
                />
              ))}
          </div>
        )}
      </section>
    </div>
  );
}
