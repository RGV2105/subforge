import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Captions, Loader2, CheckCircle2, ChevronDown, AlertCircle, ExternalLink } from "lucide-react";
import { VideoInfo, api, subscribeToJob, SegmentInfo } from "@/utils/api";

interface Props {
  projectId: string;
  video: VideoInfo;
  downloadedModels: string[];
  onUpdated: () => void;
}

const LANGUAGE_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "Detectar automáticamente" },
  { value: "es", label: "Español" },
  { value: "en", label: "Inglés" },
  { value: "pt", label: "Portugués" },
  { value: "fr", label: "Francés" },
  { value: "de", label: "Alemán" },
  { value: "it", label: "Italiano" },
  { value: "ja", label: "Japonés" },
  { value: "ko", label: "Coreano" },
  { value: "zh", label: "Chino" },
];

const MODEL_ORDER = ["tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"];

export default function TranscriptionPanel({ projectId, video, downloadedModels, onUpdated }: Props) {
  const navigate = useNavigate();
  const [showConfig, setShowConfig] = useState(false);
  const [modelSize, setModelSize] = useState(downloadedModels[0] ?? "small");
  const [language, setLanguage] = useState("");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [chunkMinutes, setChunkMinutes] = useState(10);
  const [cpuThreads, setCpuThreads] = useState(0);
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState<{ pct: number; msg: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<SegmentInfo[] | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);

  const hasTranscription = video.segment_count > 0;
  const orderedAvailable = MODEL_ORDER.filter((m) => downloadedModels.includes(m));
  const isLongVideo = (video.duration_seconds ?? 0) > 15 * 60;

  async function handleRun() {
    setRunning(true);
    setError(null);
    setProgress({ pct: 0, msg: "Iniciando..." });
    try {
      const { job_id } = await api.runTranscription(projectId, video.id, modelSize, language || null, chunkMinutes, cpuThreads);
      const unsubscribe = subscribeToJob(job_id, (data) => {
        setProgress({ pct: data.progress, msg: data.message });
        if (data.status === "completed") {
          unsubscribe();
          setRunning(false);
          setShowConfig(false);
          onUpdated();
        } else if (data.status === "error") {
          unsubscribe();
          setRunning(false);
          setError(data.error ?? "Error transcribiendo el video.");
        }
      });
    } catch (err) {
      setRunning(false);
      setError(err instanceof Error ? err.message : "Error transcribiendo el video.");
    }
  }

  async function togglePreview() {
    if (preview) {
      setPreview(null);
      return;
    }
    setLoadingPreview(true);
    try {
      const { segments } = await api.getTranscription(projectId, video.id);
      setPreview(segments.slice(0, 4));
    } catch {
      setError("No se pudo cargar la vista previa.");
    } finally {
      setLoadingPreview(false);
    }
  }

  function formatTime(seconds: number): string {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return `${m}:${String(s).padStart(2, "0")}`;
  }

  return (
    <div className="mt-3 border-t border-surface-border pt-3">
      {hasTranscription && !running ? (
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5 text-xs text-emerald-400">
            <CheckCircle2 size={13} />
            Transcripción lista ({video.segment_count} segmentos
            {video.detected_language ? `, idioma: ${video.detected_language}` : ""})
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => navigate(`/project/${projectId}/video/${video.id}/transcript`)}
              className="flex items-center gap-1 text-xs text-accent hover:text-accent-hover"
            >
              <ExternalLink size={11} />
              Editar
            </button>
            <button onClick={togglePreview} className="text-xs text-slate-500 hover:text-slate-300">
              {loadingPreview ? "..." : preview ? "Ocultar" : "Ver"}
            </button>
            <button
              onClick={() => setShowConfig((v) => !v)}
              className="text-xs text-slate-500 hover:text-slate-300"
            >
              Re-transcribir
            </button>
          </div>
        </div>
      ) : running ? (
        <div className="flex items-center gap-2 text-xs text-accent">
          <Loader2 size={13} className="animate-spin" />
          {progress?.msg ?? "Transcribiendo..."} {progress ? `— ${Math.round(progress.pct)}%` : ""}
        </div>
      ) : orderedAvailable.length === 0 ? (
        <div className="flex items-center gap-1.5 text-xs text-amber-400">
          <AlertCircle size={13} />
          Descarga un modelo de voz en Home para poder transcribir.
        </div>
      ) : (
        <button
          onClick={() => setShowConfig((v) => !v)}
          className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-slate-200"
        >
          <Captions size={13} />
          Transcribir
          <ChevronDown size={12} className={showConfig ? "rotate-180 transition-transform" : "transition-transform"} />
        </button>
      )}

      {error && <p className="mt-1.5 text-xs text-red-400">{error}</p>}

      {preview && (
        <div className="mt-2 flex flex-col gap-1 rounded-md bg-surface px-2 py-2">
          {preview.map((seg) => (
            <p key={seg.id} className="text-xs text-slate-400">
              <span className="text-slate-600">{formatTime(seg.start_time)}</span> {seg.text_original}
            </p>
          ))}
          {video.segment_count > preview.length && (
            <p className="text-xs text-slate-600">y {video.segment_count - preview.length} más...</p>
          )}
        </div>
      )}

      {showConfig && !running && orderedAvailable.length > 0 && (
        <div className="mt-2 flex flex-col gap-2">
          <div className="flex gap-2">
            <select
              value={modelSize}
              onChange={(e) => setModelSize(e.target.value)}
              className="flex-1 rounded-md border border-surface-border bg-surface px-2 py-1 text-xs text-slate-200"
            >
              {orderedAvailable.map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="flex-1 rounded-md border border-surface-border bg-surface px-2 py-1 text-xs text-slate-200"
            >
              {LANGUAGE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>{opt.label}</option>
              ))}
            </select>
          </div>

          {isLongVideo && (
            <div>
              <button
                onClick={() => setShowAdvanced((v) => !v)}
                className="text-xs text-slate-500 hover:text-slate-300"
              >
                {showAdvanced ? "Ocultar" : "Opciones avanzadas"} (video largo: se procesa por bloques)
              </button>
              {showAdvanced && (
                <div className="mt-1.5 flex gap-2">
                  <div className="flex-1">
                    <label className="block text-xs text-slate-600 mb-0.5">Minutos por bloque</label>
                    <select
                      value={chunkMinutes}
                      onChange={(e) => setChunkMinutes(Number(e.target.value))}
                      className="w-full rounded-md border border-surface-border bg-surface px-2 py-1 text-xs text-slate-200"
                    >
                      {[5, 8, 10, 12, 15].map((m) => (
                        <option key={m} value={m}>{m} min</option>
                      ))}
                    </select>
                  </div>
                  <div className="flex-1">
                    <label className="block text-xs text-slate-600 mb-0.5">Hilos de CPU</label>
                    <select
                      value={cpuThreads}
                      onChange={(e) => setCpuThreads(Number(e.target.value))}
                      className="w-full rounded-md border border-surface-border bg-surface px-2 py-1 text-xs text-slate-200"
                    >
                      <option value={0}>Automático</option>
                      {[2, 4, 6, 8].map((t) => (
                        <option key={t} value={t}>{t}</option>
                      ))}
                    </select>
                  </div>
                </div>
              )}
            </div>
          )}

          <button
            onClick={handleRun}
            className="rounded-md bg-accent hover:bg-accent-hover px-3 py-1.5 text-xs font-medium text-white transition-colors"
          >
            {hasTranscription ? "Re-transcribir con esta configuración" : "Transcribir"}
          </button>
        </div>
      )}
    </div>
  );
}
