import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { ArrowLeft, Trash2, Loader2, Check, Languages } from "lucide-react";
import { api, OcrDetection } from "@/utils/api";

const AUTOSAVE_DELAY_MS = 800;

const LANGUAGE_OPTIONS = [
  { value: "es", label: "Español" },
  { value: "en", label: "Inglés" },
  { value: "pt", label: "Portugués" },
  { value: "fr", label: "Francés" },
  { value: "de", label: "Alemán" },
];

function formatTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = (seconds % 60).toFixed(1);
  return `${m}:${s.padStart(4, "0")}`;
}

export default function OcrEditor() {
  const { projectId, videoId } = useParams<{ projectId: string; videoId: string }>();
  const navigate = useNavigate();
  const vid = Number(videoId);

  const [detections, setDetections] = useState<OcrDetection[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [translating, setTranslating] = useState(false);
  const [targetLanguage, setTargetLanguage] = useState("en");

  const lastSavedRef = useRef<Record<number, string>>({});
  const saveTimeoutRef = useRef<number | null>(null);

  const load = useCallback(async () => {
    if (!projectId || !vid) return;
    setLoading(true);
    try {
      const { detections } = await api.listOcrDetections(projectId, vid);
      setDetections(detections);
      lastSavedRef.current = Object.fromEntries(detections.map((d) => [d.id, d.text]));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error cargando las detecciones.");
    } finally {
      setLoading(false);
    }
  }, [projectId, vid]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (loading) return;
    if (saveTimeoutRef.current) window.clearTimeout(saveTimeoutRef.current);

    saveTimeoutRef.current = window.setTimeout(async () => {
      const dirty = detections.filter((d) => lastSavedRef.current[d.id] !== d.text);
      if (dirty.length === 0 || !projectId) return;

      setSaving(true);
      try {
        for (const d of dirty) {
          await api.updateOcrDetection(projectId, vid, d.id, { text: d.text });
          lastSavedRef.current[d.id] = d.text;
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Error guardando cambios.");
      } finally {
        setSaving(false);
      }
    }, AUTOSAVE_DELAY_MS);

    return () => {
      if (saveTimeoutRef.current) window.clearTimeout(saveTimeoutRef.current);
    };
  }, [detections, projectId, vid, loading]);

  function handleTextChange(id: number, text: string) {
    setDetections((prev) => prev.map((d) => (d.id === id ? { ...d, text } : d)));
  }

  async function handleToggleIncluded(id: number, included: boolean) {
    if (!projectId) return;
    setDetections((prev) => prev.map((d) => (d.id === id ? { ...d, included } : d)));
    try {
      await api.updateOcrDetection(projectId, vid, id, { included });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error actualizando la detección.");
    }
  }

  async function handleDelete(id: number) {
    if (!projectId) return;
    if (!confirm("¿Eliminar esta detección?")) return;
    try {
      await api.deleteOcrDetection(projectId, vid, id);
      setDetections((prev) => prev.filter((d) => d.id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error eliminando la detección.");
    }
  }

  async function handleTranslate() {
    if (!projectId) return;
    setTranslating(true);
    setError(null);
    try {
      await api.translateOcr(projectId, vid, "nllb-200-distilled-600m", "es", targetLanguage);
      // La traducción de OCR corre en background; refrescamos tras un
      // momento razonable. Para lotes muy grandes convendría suscribirse
      // al job por WebSocket como en TranslationPanel — se deja simple
      // aquí dado el volumen típico de detecciones OCR (decenas, no cientos).
      setTimeout(load, 2000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error traduciendo las detecciones.");
    } finally {
      setTranslating(false);
    }
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-surface flex items-center justify-center text-slate-500 text-sm">
        Cargando detecciones...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-surface px-8 py-8">
      <header className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-4">
          <button
            onClick={() => navigate(`/project/${projectId}`)}
            className="text-slate-400 hover:text-slate-200 transition-colors"
          >
            <ArrowLeft size={20} />
          </button>
          <h1 className="text-base font-semibold text-slate-100">Texto detectado en pantalla (OCR)</h1>
        </div>

        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500 flex items-center gap-1 mr-2">
            {saving ? (
              <>
                <Loader2 size={12} className="animate-spin" /> Guardando...
              </>
            ) : (
              <>
                <Check size={12} className="text-emerald-500" /> Guardado
              </>
            )}
          </span>
          <select
            value={targetLanguage}
            onChange={(e) => setTargetLanguage(e.target.value)}
            className="rounded-md border border-surface-border bg-surface-raised px-2 py-1.5 text-xs text-slate-200"
          >
            {LANGUAGE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
          <button
            onClick={handleTranslate}
            disabled={translating || detections.length === 0}
            className="flex items-center gap-1.5 rounded-lg bg-accent hover:bg-accent-hover disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-white transition-colors"
          >
            {translating ? <Loader2 size={13} className="animate-spin" /> : <Languages size={13} />}
            Traducir todo
          </button>
        </div>
      </header>

      {error && (
        <div className="mb-4 rounded-lg border border-red-900/50 bg-red-950/30 px-4 py-2 text-sm text-red-300">
          {error}
        </div>
      )}

      {detections.length === 0 ? (
        <div className="rounded-xl border border-dashed border-surface-border bg-surface-raised/50 p-10 text-center">
          <p className="text-sm text-slate-500">No hay detecciones de texto en pantalla para este video.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {detections.map((det) => (
            <div
              key={det.id}
              className={`rounded-xl border bg-surface-raised overflow-hidden ${
                det.included ? "border-surface-border" : "border-surface-border opacity-50"
              }`}
            >
              <div className="flex gap-3 p-3">
                {det.frame_filename && projectId && (
                  <img
                    src={api.ocrFrameUrl(projectId, vid, det.id)}
                    alt="Frame"
                    className="w-24 h-16 object-cover rounded-md shrink-0 bg-black/40"
                  />
                )}
                <div className="flex-1 min-w-0">
                  <p className="text-xs text-slate-500 tabular-nums mb-1">
                    {formatTime(det.start_time)} — {formatTime(det.end_time)}
                    {det.confidence !== null && (
                      <span className="ml-2 text-slate-600">{Math.round(det.confidence * 100)}% confianza</span>
                    )}
                  </p>
                  <textarea
                    value={det.text}
                    onChange={(e) => handleTextChange(det.id, e.target.value)}
                    rows={2}
                    className="w-full resize-none rounded-md border border-transparent bg-transparent px-1 py-0.5 text-sm text-slate-200 hover:border-surface-border focus:border-accent focus:bg-surface focus:outline-none transition-colors"
                  />
                  {det.text_translated && (
                    <p className="mt-1 text-xs text-slate-400 italic px-1">{det.text_translated}</p>
                  )}
                </div>
                <div className="flex flex-col items-center gap-2 shrink-0">
                  <label className="flex items-center gap-1 text-xs text-slate-500 cursor-pointer" title="Incluir en subtítulos">
                    <input
                      type="checkbox"
                      checked={det.included}
                      onChange={(e) => handleToggleIncluded(det.id, e.target.checked)}
                    />
                  </label>
                  <button
                    onClick={() => handleDelete(det.id)}
                    className="text-slate-500 hover:text-red-400"
                    title="Eliminar"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
