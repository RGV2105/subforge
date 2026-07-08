import { useCallback, useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { ArrowLeft, Download, Loader2 } from "lucide-react";
import { api, DEFAULT_SUBTITLE_RULES, SubtitleRules, SubtitleCuePreview } from "@/utils/api";

const FORMATS = [
  { value: "srt", label: "SRT" },
  { value: "ass", label: "ASS" },
  { value: "ssa", label: "SSA" },
  { value: "vtt", label: "VTT" },
  { value: "txt", label: "TXT" },
  { value: "lrc", label: "LRC" },
];

function formatTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = (seconds % 60).toFixed(1);
  return `${m}:${s.padStart(4, "0")}`;
}

function triggerDownload(url: string, filename: string) {
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

export default function SubtitleExport() {
  const { projectId, videoId } = useParams<{ projectId: string; videoId: string }>();
  const navigate = useNavigate();
  const vid = Number(videoId);

  const [source, setSource] = useState<"original" | "translated">("original");
  const [includeOcr, setIncludeOcr] = useState(false);
  const [rules, setRules] = useState<SubtitleRules>(DEFAULT_SUBTITLE_RULES);

  const [cueCount, setCueCount] = useState<number | null>(null);
  const [preview, setPreview] = useState<SubtitleCuePreview[]>([]);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [exportingFormat, setExportingFormat] = useState<string | null>(null);
  const [lastExported, setLastExported] = useState<string | null>(null);

  const runPreview = useCallback(async () => {
    if (!projectId) return;
    setLoadingPreview(true);
    setError(null);
    try {
      const res = await api.previewSubtitles(projectId, vid, source, includeOcr, rules);
      setCueCount(res.cue_count);
      setPreview(res.cues.slice(0, 6));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error generando la vista previa.");
      setCueCount(null);
      setPreview([]);
    } finally {
      setLoadingPreview(false);
    }
  }, [projectId, vid, source, includeOcr, rules]);

  useEffect(() => {
    const timeout = setTimeout(runPreview, 400);
    return () => clearTimeout(timeout);
  }, [runPreview]);

  function updateRule<K extends keyof SubtitleRules>(key: K, value: SubtitleRules[K]) {
    setRules((prev) => ({ ...prev, [key]: value }));
  }

  async function handleExport(format: string) {
    if (!projectId) return;
    setExportingFormat(format);
    setError(null);
    try {
      const res = await api.exportSubtitles(projectId, vid, format, source, includeOcr, rules);
      const url = api.subtitleDownloadUrl(projectId, vid, res.filename);
      triggerDownload(url, res.filename);
      setLastExported(res.filename);
    } catch (err) {
      setError(err instanceof Error ? err.message : `Error exportando a ${format.toUpperCase()}.`);
    } finally {
      setExportingFormat(null);
    }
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
        <h1 className="text-base font-semibold text-slate-100">Generar subtítulos</h1>
      </header>

      {error && (
        <div className="mb-4 rounded-lg border border-red-900/50 bg-red-950/30 px-4 py-2 text-sm text-red-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Panel de configuración */}
        <div className="rounded-xl border border-surface-border bg-surface-raised p-5 flex flex-col gap-5 h-fit">
          <div>
            <p className="text-xs font-semibold text-slate-300 mb-2">Fuente del texto</p>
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

          <label className="flex items-center gap-2 text-sm text-slate-300">
            <input type="checkbox" checked={includeOcr} onChange={(e) => setIncludeOcr(e.target.checked)} />
            Incluir texto detectado en pantalla (OCR)
          </label>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-slate-500 mb-1">Caracteres por línea</label>
              <input
                type="number"
                value={rules.max_chars_per_line}
                onChange={(e) => updateRule("max_chars_per_line", Number(e.target.value))}
                className="w-full rounded-md border border-surface-border bg-surface px-2 py-1 text-sm text-slate-200"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-500 mb-1">Líneas máximas</label>
              <select
                value={rules.max_lines}
                onChange={(e) => updateRule("max_lines", Number(e.target.value))}
                className="w-full rounded-md border border-surface-border bg-surface px-2 py-1 text-sm text-slate-200"
              >
                <option value={1}>1</option>
                <option value={2}>2</option>
                <option value={3}>3</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-500 mb-1">Velocidad de lectura (car/s)</label>
              <input
                type="number"
                value={rules.max_chars_per_second}
                onChange={(e) => updateRule("max_chars_per_second", Number(e.target.value))}
                className="w-full rounded-md border border-surface-border bg-surface px-2 py-1 text-sm text-slate-200"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-500 mb-1">Duración mínima (s)</label>
              <input
                type="number"
                step="0.1"
                value={rules.min_duration}
                onChange={(e) => updateRule("min_duration", Number(e.target.value))}
                className="w-full rounded-md border border-surface-border bg-surface px-2 py-1 text-sm text-slate-200"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-500 mb-1">Duración máxima (s)</label>
              <input
                type="number"
                step="0.5"
                value={rules.max_duration}
                onChange={(e) => updateRule("max_duration", Number(e.target.value))}
                className="w-full rounded-md border border-surface-border bg-surface px-2 py-1 text-sm text-slate-200"
              />
            </div>
          </div>

          <div>
            <p className="text-xs font-semibold text-slate-300 mb-2">Exportar</p>
            <div className="grid grid-cols-3 gap-2">
              {FORMATS.map((fmt) => (
                <button
                  key={fmt.value}
                  onClick={() => handleExport(fmt.value)}
                  disabled={exportingFormat !== null || cueCount === 0}
                  className="flex items-center justify-center gap-1.5 rounded-lg border border-surface-border hover:border-accent/60 disabled:opacity-40 px-3 py-2 text-sm text-slate-200 transition-colors"
                >
                  {exportingFormat === fmt.value ? (
                    <Loader2 size={13} className="animate-spin" />
                  ) : (
                    <Download size={13} />
                  )}
                  {fmt.label}
                </button>
              ))}
            </div>
            {lastExported && (
              <p className="mt-2 text-xs text-emerald-400">Descargado: {lastExported}</p>
            )}
          </div>
        </div>

        {/* Vista previa */}
        <div className="rounded-xl border border-surface-border bg-surface-raised p-5">
          <div className="flex items-center justify-between mb-3">
            <p className="text-xs font-semibold text-slate-300">Vista previa</p>
            <span className="text-xs text-slate-500">
              {loadingPreview ? "calculando..." : cueCount !== null ? `${cueCount} líneas de subtítulo` : ""}
            </span>
          </div>

          {cueCount === 0 && !loadingPreview && (
            <p className="text-sm text-slate-500">
              No hay contenido para generar subtítulos con esta configuración.
            </p>
          )}

          <div className="flex flex-col gap-2">
            {preview.map((cue, i) => (
              <div key={i} className="rounded-lg bg-surface px-3 py-2">
                <p className="text-xs text-slate-500 tabular-nums mb-0.5">
                  {formatTime(cue.start)} → {formatTime(cue.end)}
                </p>
                <p className="text-sm text-slate-200 whitespace-pre-line">{cue.text}</p>
              </div>
            ))}
            {cueCount !== null && cueCount > preview.length && (
              <p className="text-xs text-slate-600 text-center">y {cueCount - preview.length} más...</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
