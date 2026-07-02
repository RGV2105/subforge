import { useState } from "react";
import { Languages, Loader2, CheckCircle2, ChevronDown, AlertCircle } from "lucide-react";
import { VideoInfo, api, subscribeToJob } from "@/utils/api";

interface Props {
  projectId: string;
  video: VideoInfo;
  downloadedModels: string[];
  onUpdated: () => void;
}

const LANGUAGE_OPTIONS: { value: string; label: string }[] = [
  { value: "es", label: "Español" },
  { value: "en", label: "Inglés" },
  { value: "pt", label: "Portugués" },
  { value: "fr", label: "Francés" },
  { value: "de", label: "Alemán" },
  { value: "it", label: "Italiano" },
  { value: "ja", label: "Japonés" },
  { value: "ko", label: "Coreano" },
  { value: "zh", label: "Chino" },
  { value: "ru", label: "Ruso" },
  { value: "ar", label: "Árabe" },
  { value: "nl", label: "Neerlandés" },
];

export default function TranslationPanel({ projectId, video, downloadedModels, onUpdated }: Props) {
  const [showConfig, setShowConfig] = useState(false);
  const [engineId] = useState(downloadedModels[0]);
  const [targetLanguage, setTargetLanguage] = useState("en");
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState<{ pct: number; msg: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const hasTranslation = video.translated_segment_count > 0;
  const sourceLanguage = video.detected_language ?? "es";

  async function handleRun() {
    if (!engineId) return;
    setRunning(true);
    setError(null);
    setProgress({ pct: 0, msg: "Iniciando..." });
    try {
      const { job_id } = await api.runTranslation(projectId, video.id, engineId, sourceLanguage, targetLanguage, true);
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
          setError(data.error ?? "Error traduciendo el video.");
        }
      });
    } catch (err) {
      setRunning(false);
      setError(err instanceof Error ? err.message : "Error traduciendo el video.");
    }
  }

  return (
    <div className="mt-3 border-t border-surface-border pt-3">
      {hasTranslation && !running ? (
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5 text-xs text-emerald-400">
            <CheckCircle2 size={13} />
            Traducido a {video.translation_target_language} ({video.translated_segment_count}/{video.segment_count})
          </div>
          <button
            onClick={() => setShowConfig((v) => !v)}
            className="text-xs text-slate-500 hover:text-slate-300"
          >
            Actualizar
          </button>
        </div>
      ) : running ? (
        <div className="flex items-center gap-2 text-xs text-accent">
          <Loader2 size={13} className="animate-spin" />
          {progress?.msg ?? "Traduciendo..."} {progress ? `— ${Math.round(progress.pct)}%` : ""}
        </div>
      ) : downloadedModels.length === 0 ? (
        <div className="flex items-center gap-1.5 text-xs text-amber-400">
          <AlertCircle size={13} />
          Descarga un motor de traducción en Home (ej. NLLB-200).
        </div>
      ) : (
        <button
          onClick={() => setShowConfig((v) => !v)}
          className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-slate-200"
        >
          <Languages size={13} />
          Traducir
          <ChevronDown size={12} className={showConfig ? "rotate-180 transition-transform" : "transition-transform"} />
        </button>
      )}

      {error && <p className="mt-1.5 text-xs text-red-400">{error}</p>}

      {showConfig && !running && downloadedModels.length > 0 && (
        <div className="mt-2 flex flex-col gap-2">
          <p className="text-xs text-slate-500">Desde: {sourceLanguage}</p>
          <select
            value={targetLanguage}
            onChange={(e) => setTargetLanguage(e.target.value)}
            className="rounded-md border border-surface-border bg-surface px-2 py-1 text-xs text-slate-200"
          >
            {LANGUAGE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
          <button
            onClick={handleRun}
            className="rounded-md bg-accent hover:bg-accent-hover px-3 py-1.5 text-xs font-medium text-white transition-colors"
          >
            {hasTranslation ? "Actualizar traducción" : "Traducir"}
          </button>
        </div>
      )}
    </div>
  );
}
