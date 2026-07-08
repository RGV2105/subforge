import { useCallback, useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { ArrowLeft, Download, Loader2, Film, Trash2 } from "lucide-react";
import {
  api,
  DEFAULT_SUBTITLE_RULES,
  EncoderInfo,
  ExportInfo,
  VideoInfo,
  subscribeToJob,
} from "@/utils/api";
import { formatFileSize } from "@/utils/format";

const QUALITY_OPTIONS = [
  { value: "low", label: "Baja (rápida)" },
  { value: "medium", label: "Media" },
  { value: "high", label: "Alta (lenta)" },
];

const RESOLUTION_OPTIONS = [
  { value: "", label: "Original" },
  { value: "1920x1080", label: "1080p" },
  { value: "1280x720", label: "720p" },
  { value: "854x480", label: "480p" },
];

export default function ExportVideo() {
  const { projectId, videoId } = useParams<{ projectId: string; videoId: string }>();
  const navigate = useNavigate();
  const vid = Number(videoId);

  const [video, setVideo] = useState<VideoInfo | null>(null);
  const [encoders, setEncoders] = useState<EncoderInfo[]>([]);
  const [encoder, setEncoder] = useState("libx264");
  const [quality, setQuality] = useState("medium");
  const [resolution, setResolution] = useState("");
  const [source, setSource] = useState<"original" | "translated">("original");
  const [includeOcr, setIncludeOcr] = useState(false);

  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState<{ pct: number; msg: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [exports, setExports] = useState<ExportInfo[]>([]);

  const loadExports = useCallback(async () => {
    if (!projectId) return;
    try {
      const { exports } = await api.listExports(projectId);
      setExports(exports);
    } catch (err) {
      console.error(err);
    }
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    api.listVideos(projectId).then(({ videos }) => {
      setVideo(videos.find((v) => v.id === vid) ?? null);
    });
    api.listEncoders(projectId, vid).then(({ encoders }) => setEncoders(encoders));
    loadExports();
  }, [projectId, vid, loadExports]);

  async function handleExport() {
    if (!projectId) return;
    setRunning(true);
    setError(null);
    setProgress({ pct: 0, msg: "Iniciando..." });
    try {
      const { job_id } = await api.exportVideo(
        projectId, vid, encoder, quality, resolution || null, source, includeOcr, DEFAULT_SUBTITLE_RULES
      );
      const unsubscribe = subscribeToJob(job_id, (data) => {
        setProgress({ pct: data.progress, msg: data.message });
        if (data.status === "completed") {
          unsubscribe();
          setRunning(false);
          loadExports();
        } else if (data.status === "error") {
          unsubscribe();
          setRunning(false);
          setError(data.error ?? "Error exportando el video.");
        }
      });
    } catch (err) {
      setRunning(false);
      setError(err instanceof Error ? err.message : "Error exportando el video.");
    }
  }

  function handleDownload(filename: string) {
    if (!projectId) return;
    const link = document.createElement("a");
    link.href = api.exportDownloadUrl(projectId, filename);
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  }

  async function handleDelete(filename: string) {
    if (!projectId) return;
    if (!confirm(`¿Eliminar "${filename}"? Esta acción no se puede deshacer.`)) return;
    await api.deleteExport(projectId, filename);
    loadExports();
  }

  return (
    <div className="min-h-screen bg-surface px-8 py-8">
      <header className="flex items-center gap-4 mb-6">
        <button
          onClick={() => navigate(`/project/${projectId}`)}
          className="text-slate-400 hover:text-slate-200 transition-colors"
        >
          <ArrowLeft size={20} />
        </button>
        <h1 className="text-base font-semibold text-slate-100">Exportar video con subtítulos incrustados</h1>
      </header>

      {error && (
        <div className="mb-4 rounded-lg border border-red-900/50 bg-red-950/30 px-4 py-2 text-sm text-red-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-surface-border bg-surface-raised p-5 flex flex-col gap-4 h-fit">
          <div>
            <label className="block text-xs text-slate-500 mb-1">Codec / Encoder</label>
            <select
              value={encoder}
              onChange={(e) => setEncoder(e.target.value)}
              className="w-full rounded-md border border-surface-border bg-surface px-2 py-1.5 text-sm text-slate-200"
            >
              {encoders.map((enc) => (
                <option key={enc.id} value={enc.id}>
                  {enc.label}{enc.hardware ? " (hardware)" : ""}
                </option>
              ))}
            </select>
            {encoders.find((e) => e.id === encoder)?.hardware && (
              <p className="mt-1 text-xs text-amber-400">
                Este encoder requiere hardware compatible. Si la exportación falla, probá con una opción "(CPU)".
              </p>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-slate-500 mb-1">Calidad</label>
              <select
                value={quality}
                onChange={(e) => setQuality(e.target.value)}
                className="w-full rounded-md border border-surface-border bg-surface px-2 py-1.5 text-sm text-slate-200"
              >
                {QUALITY_OPTIONS.map((q) => (
                  <option key={q.value} value={q.value}>{q.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-500 mb-1">Resolución</label>
              <select
                value={resolution}
                onChange={(e) => setResolution(e.target.value)}
                className="w-full rounded-md border border-surface-border bg-surface px-2 py-1.5 text-sm text-slate-200"
              >
                {RESOLUTION_OPTIONS.map((r) => (
                  <option key={r.value} value={r.value}>{r.label}</option>
                ))}
              </select>
            </div>
          </div>

          {(video?.translated_segment_count ?? 0) > 0 && (
            <div>
              <label className="block text-xs text-slate-500 mb-1">Fuente de subtítulos</label>
              <div className="flex gap-2">
                <button
                  onClick={() => setSource("original")}
                  className={`flex-1 rounded-lg px-3 py-1.5 text-sm transition-colors ${
                    source === "original" ? "bg-accent text-white" : "border border-surface-border text-slate-400"
                  }`}
                >
                  Original
                </button>
                <button
                  onClick={() => setSource("translated")}
                  className={`flex-1 rounded-lg px-3 py-1.5 text-sm transition-colors ${
                    source === "translated" ? "bg-accent text-white" : "border border-surface-border text-slate-400"
                  }`}
                >
                  Traducción
                </button>
              </div>
            </div>
          )}

          {(video?.ocr_detection_count ?? 0) > 0 && (
            <label className="flex items-center gap-2 text-sm text-slate-300">
              <input type="checkbox" checked={includeOcr} onChange={(e) => setIncludeOcr(e.target.checked)} />
              Incluir texto detectado en pantalla (OCR)
            </label>
          )}

          {running ? (
            <div className="flex items-center gap-2 text-sm text-accent">
              <Loader2 size={15} className="animate-spin" />
              {progress?.msg ?? "Exportando..."} {progress ? `— ${Math.round(progress.pct)}%` : ""}
            </div>
          ) : (
            <button
              onClick={handleExport}
              className="rounded-lg bg-accent hover:bg-accent-hover px-4 py-2 text-sm font-medium text-white transition-colors"
            >
              Exportar video
            </button>
          )}
        </div>

        <div className="rounded-xl border border-surface-border bg-surface-raised p-5">
          <p className="text-xs font-semibold text-slate-300 mb-3">Videos exportados</p>
          {exports.length === 0 ? (
            <p className="text-sm text-slate-500">Todavía no exportaste ningún video de este proyecto.</p>
          ) : (
            <div className="flex flex-col gap-2">
              {exports.map((exp) => (
                <div
                  key={exp.filename}
                  className="flex items-center justify-between rounded-lg bg-surface px-3 py-2"
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <Film size={15} className="text-slate-500 shrink-0" />
                    <div className="min-w-0">
                      <p className="text-sm text-slate-200 truncate">{exp.filename}</p>
                      <p className="text-xs text-slate-500">{formatFileSize(exp.size_bytes)}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      onClick={() => handleDownload(exp.filename)}
                      className="rounded-md p-1.5 text-slate-400 hover:text-accent"
                      title="Descargar"
                    >
                      <Download size={15} />
                    </button>
                    <button
                      onClick={() => handleDelete(exp.filename)}
                      className="rounded-md p-1.5 text-slate-400 hover:text-red-400"
                      title="Eliminar"
                    >
                      <Trash2 size={15} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
