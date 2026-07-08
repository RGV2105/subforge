import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ScanText, Loader2, CheckCircle2, ChevronDown, AlertCircle, ExternalLink } from "lucide-react";
import { VideoInfo, api, subscribeToJob } from "@/utils/api";

interface Props {
  projectId: string;
  video: VideoInfo;
  downloadedModels: string[];
  downloadedTranslationModels: string[];
  onUpdated: () => void;
}

const LANGUAGE_OPTIONS = [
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

const INTERVAL_OPTIONS = [1, 2, 3, 5, 10];

export default function OcrPanel({ projectId, video, downloadedModels, downloadedTranslationModels, onUpdated }: Props) {
  const navigate = useNavigate();
  const [showConfig, setShowConfig] = useState(false);
  const [languages, setLanguages] = useState<string[]>(video.detected_language ? [video.detected_language] : ["es"]);
  const [interval, setInterval] = useState(3);
  const [translateEnabled, setTranslateEnabled] = useState(false);
  const [translateTo, setTranslateTo] = useState("es");
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState<{ pct: number; msg: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [translationNote, setTranslationNote] = useState<string | null>(null);

  const hasDetections = video.ocr_detection_count > 0;
  const engineId = downloadedModels[0];
  const translationEngineId = downloadedTranslationModels[0];

  function toggleLanguage(lang: string) {
    setLanguages((prev) => (prev.includes(lang) ? prev.filter((l) => l !== lang) : [...prev, lang]));
  }

  async function handleRun() {
    if (!engineId || languages.length === 0) return;
    setRunning(true);
    setError(null);
    setTranslationNote(null);
    setProgress({ pct: 0, msg: "Iniciando..." });
    try {
      const { job_id } = await api.runOcr(
        projectId, video.id, engineId, languages, interval,
        translateEnabled ? translateTo : null,
        translationEngineId
      );
      const unsubscribe = subscribeToJob(job_id, async (data) => {
        setProgress({ pct: data.progress, msg: data.message });
        if (data.status === "completed") {
          unsubscribe();
          setRunning(false);
          setShowConfig(false);
          try {
            const jobStatus = await api.getJobStatus(job_id);
            const result = jobStatus.result as { translation_error?: string; translated_to?: string } | null;
            if (result?.translation_error) {
              setTranslationNote(`El texto se detectó bien, pero la traducción no se pudo aplicar: ${result.translation_error}`);
            }
          } catch {
            /* no crítico si esta consulta extra falla */
          }
          onUpdated();
        } else if (data.status === "error") {
          unsubscribe();
          setRunning(false);
          setError(data.error ?? "Error analizando el video.");
        }
      });
    } catch (err) {
      setRunning(false);
      setError(err instanceof Error ? err.message : "Error analizando el video.");
    }
  }

  return (
    <div className="mt-3 border-t border-surface-border pt-3">
      {hasDetections && !running ? (
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5 text-xs text-emerald-400">
            <CheckCircle2 size={13} />
            {video.ocr_detection_count} texto(s) detectado(s)
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => navigate(`/project/${projectId}/video/${video.id}/ocr`)}
              className="flex items-center gap-1 text-xs text-accent hover:text-accent-hover"
            >
              <ExternalLink size={11} />
              Revisar
            </button>
            <button onClick={() => setShowConfig((v) => !v)} className="text-xs text-slate-500 hover:text-slate-300">
              Re-analizar
            </button>
          </div>
        </div>
      ) : running ? (
        <div className="flex items-center gap-2 text-xs text-accent">
          <Loader2 size={13} className="animate-spin" />
          {progress?.msg ?? "Analizando..."} {progress ? `— ${Math.round(progress.pct)}%` : ""}
        </div>
      ) : downloadedModels.length === 0 ? (
        <div className="flex items-center gap-1.5 text-xs text-amber-400">
          <AlertCircle size={13} />
          Descarga un motor OCR en Home (ej. EasyOCR).
        </div>
      ) : (
        <button
          onClick={() => setShowConfig((v) => !v)}
          className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-slate-200"
        >
          <ScanText size={13} />
          Detectar texto en pantalla
          <ChevronDown size={12} className={showConfig ? "rotate-180 transition-transform" : "transition-transform"} />
        </button>
      )}

      {error && <p className="mt-1.5 text-xs text-red-400">{error}</p>}
      {translationNote && <p className="mt-1.5 text-xs text-amber-400">{translationNote}</p>}

      {showConfig && !running && downloadedModels.length > 0 && (
        <div className="mt-2 flex flex-col gap-2">
          <p className="text-xs text-slate-500">Idiomas del texto en pantalla:</p>
          <div className="flex flex-wrap gap-1">
            {LANGUAGE_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                onClick={() => toggleLanguage(opt.value)}
                className={`rounded px-2 py-0.5 text-xs transition-colors ${
                  languages.includes(opt.value)
                    ? "bg-accent text-white"
                    : "bg-surface border border-surface-border text-slate-400 hover:text-slate-200"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-2">
            <label className="text-xs text-slate-500">Analizar cada</label>
            <select
              value={interval}
              onChange={(e) => setInterval(Number(e.target.value))}
              className="rounded-md border border-surface-border bg-surface px-2 py-1 text-xs text-slate-200"
            >
              {INTERVAL_OPTIONS.map((s) => (
                <option key={s} value={s}>{s}s</option>
              ))}
            </select>
          </div>

          <div className="border-t border-surface-border pt-2">
            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={translateEnabled}
                onChange={(e) => setTranslateEnabled(e.target.checked)}
                disabled={downloadedTranslationModels.length === 0}
              />
              Traducir automáticamente el texto detectado
            </label>
            {downloadedTranslationModels.length === 0 ? (
              <p className="mt-1 text-xs text-slate-600">
                Descarga un motor de traducción (ej. NLLB-200) en Home para poder activar esto.
              </p>
            ) : translateEnabled ? (
              <select
                value={translateTo}
                onChange={(e) => setTranslateTo(e.target.value)}
                className="mt-1.5 w-full rounded-md border border-surface-border bg-surface px-2 py-1 text-xs text-slate-200"
              >
                {LANGUAGE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>Traducir a: {opt.label}</option>
                ))}
              </select>
            ) : null}
          </div>

          <button
            onClick={handleRun}
            disabled={languages.length === 0}
            className="rounded-md bg-accent hover:bg-accent-hover disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-white transition-colors"
          >
            {hasDetections ? "Re-analizar" : "Analizar video"}
          </button>
        </div>
      )}
    </div>
  );
}
