import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { ArrowLeft, Undo2, Redo2, Search, SpellCheck2, Loader2, Check, Languages } from "lucide-react";
import { api, SegmentInfo, SpellcheckIssue } from "@/utils/api";
import SegmentEditorRow from "@/components/SegmentEditorRow";

const AUTOSAVE_DELAY_MS = 800;

export default function TranscriptionEditor() {
  const { projectId, videoId } = useParams<{ projectId: string; videoId: string }>();
  const navigate = useNavigate();
  const vid = Number(videoId);

  const [segments, setSegments] = useState<SegmentInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Undo/redo: pila de snapshots del arreglo de segmentos, capturados
  // antes de cada bloque de cambios (al enfocar una línea, o antes de
  // una operación estructural como unir/dividir/reemplazar).
  const [history, setHistory] = useState<SegmentInfo[][]>([]);
  const [future, setFuture] = useState<SegmentInfo[][]>([]);
  const focusPushedRef = useRef(false);

  // Autoguardado: compara contra el último texto confirmado por el
  // backend y solo envía lo que cambió, con debounce.
  const lastSavedRef = useRef<Record<number, { original: string; translated: string | null }>>({});
  const saveTimeoutRef = useRef<number | null>(null);

  // Editor bilingüe: la columna de traducción solo se muestra si al
  // menos un segmento ya tiene texto traducido (Fase 7).
  const [showTranslation, setShowTranslation] = useState(false);

  // Buscar y reemplazar
  const [showSearch, setShowSearch] = useState(false);
  const [findText, setFindText] = useState("");
  const [replaceText, setReplaceText] = useState("");
  const [caseSensitive, setCaseSensitive] = useState(false);
  const [replaceMsg, setReplaceMsg] = useState<string | null>(null);

  // Corrector ortográfico
  const [showSpellcheck, setShowSpellcheck] = useState(false);
  const [spellIssues, setSpellIssues] = useState<SpellcheckIssue[] | null>(null);
  const [spellLoading, setSpellLoading] = useState(false);
  const [spellLanguage, setSpellLanguage] = useState("es");

  const load = useCallback(async () => {
    if (!projectId || !vid) return;
    setLoading(true);
    try {
      const { segments } = await api.getTranscription(projectId, vid);
      setSegments(segments);
      lastSavedRef.current = Object.fromEntries(
        segments.map((s) => [s.id, { original: s.text_original, translated: s.text_translated }])
      );
      if (segments.some((s) => s.text_translated !== null)) {
        setShowTranslation(true);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error cargando la transcripción.");
    } finally {
      setLoading(false);
    }
  }, [projectId, vid]);

  useEffect(() => {
    load();
  }, [load]);

  // --- Autoguardado con debounce ---
  useEffect(() => {
    if (loading) return;
    if (saveTimeoutRef.current) window.clearTimeout(saveTimeoutRef.current);

    saveTimeoutRef.current = window.setTimeout(async () => {
      const dirty = segments.filter((s) => {
        const saved = lastSavedRef.current[s.id];
        if (!saved) return true;
        return saved.original !== s.text_original || saved.translated !== s.text_translated;
      });
      if (dirty.length === 0 || !projectId) return;

      setSaving(true);
      try {
        const payload = segments.map((s) => ({
          id: s.id,
          start_time: s.start_time,
          end_time: s.end_time,
          text_original: s.text_original,
          text_translated: s.text_translated,
        }));
        await api.saveSegments(projectId, vid, payload);
        for (const s of segments) {
          lastSavedRef.current[s.id] = { original: s.text_original, translated: s.text_translated };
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
  }, [segments, projectId, vid, loading]);

  // --- Undo / Redo ---
  function pushHistory(snapshot: SegmentInfo[]) {
    setHistory((h) => [...h.slice(-49), snapshot]); // tope de 50 pasos
    setFuture([]);
  }

  function handleFocusRow() {
    if (!focusPushedRef.current) {
      pushHistory(segments);
      focusPushedRef.current = true;
    }
  }

  function handleBlurAny() {
    focusPushedRef.current = false;
  }

  function undo() {
    setHistory((h) => {
      if (h.length === 0) return h;
      const prev = h[h.length - 1];
      setFuture((f) => [segments, ...f]);
      setSegments(prev);
      return h.slice(0, -1);
    });
  }

  function redo() {
    setFuture((f) => {
      if (f.length === 0) return f;
      const next = f[0];
      setHistory((h) => [...h, segments]);
      setSegments(next);
      return f.slice(1);
    });
  }

  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key === "z" && !e.shiftKey) {
        e.preventDefault();
        undo();
      } else if ((e.ctrlKey || e.metaKey) && (e.key === "y" || (e.key === "z" && e.shiftKey))) {
        e.preventDefault();
        redo();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [segments, history, future]);

  // --- Edición de texto ---
  function handleTextChange(id: number, text: string) {
    setSegments((prev) => prev.map((s) => (s.id === id ? { ...s, text_original: text } : s)));
  }

  function handleTranslatedChange(id: number, text: string) {
    setSegments((prev) => prev.map((s) => (s.id === id ? { ...s, text_translated: text } : s)));
  }

  function toPayload(s: SegmentInfo) {
    return {
      id: s.id,
      start_time: s.start_time,
      end_time: s.end_time,
      text_original: s.text_original,
      text_translated: s.text_translated,
    };
  }

  // --- Unir con la siguiente ---
  async function handleMergeWithNext(id: number) {
    const index = segments.findIndex((s) => s.id === id);
    if (index === -1 || index === segments.length - 1) return;

    pushHistory(segments);
    const current = segments[index];
    const next = segments[index + 1];
    const combinedTranslated =
      current.text_translated || next.text_translated
        ? `${(current.text_translated ?? "").trim()} ${(next.text_translated ?? "").trim()}`.trim()
        : null;
    const merged = {
      id: current.id,
      start_time: current.start_time,
      end_time: next.end_time,
      text_original: `${current.text_original.trim()} ${next.text_original.trim()}`.trim(),
      text_translated: combinedTranslated,
    };
    const newList = [
      ...segments.slice(0, index).map(toPayload),
      merged,
      ...segments.slice(index + 2).map(toPayload),
    ];

    setSaving(true);
    try {
      if (!projectId) return;
      await api.saveSegments(projectId, vid, newList);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error uniendo segmentos.");
    } finally {
      setSaving(false);
    }
  }

  // --- Dividir ---
  async function handleSplit(id: number, splitIndex: number) {
    const index = segments.findIndex((s) => s.id === id);
    if (index === -1) return;

    pushHistory(segments);
    const seg = segments[index];
    const leftText = seg.text_original.slice(0, splitIndex).trim();
    const rightText = seg.text_original.slice(splitIndex).trim();
    if (!leftText || !rightText) return;

    const fraction = leftText.length / seg.text_original.length;
    const splitTime = seg.start_time + (seg.end_time - seg.start_time) * fraction;

    const left = {
      id: seg.id,
      start_time: seg.start_time,
      end_time: splitTime,
      text_original: leftText,
      text_translated: seg.text_translated, // se conserva en la primera mitad; re-traducir para ajustar
    };
    const right = {
      id: null,
      start_time: splitTime,
      end_time: seg.end_time,
      text_original: rightText,
      text_translated: null,
    };

    const newList = [
      ...segments.slice(0, index).map(toPayload),
      left,
      right,
      ...segments.slice(index + 1).map(toPayload),
    ];

    setSaving(true);
    try {
      if (!projectId) return;
      await api.saveSegments(projectId, vid, newList);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error dividiendo el segmento.");
    } finally {
      setSaving(false);
    }
  }

  // --- Buscar y reemplazar ---
  const matchCount = findText
    ? segments.reduce((acc, s) => {
        const haystack = caseSensitive ? s.text_original : s.text_original.toLowerCase();
        const needle = caseSensitive ? findText : findText.toLowerCase();
        if (!needle) return acc;
        return acc + haystack.split(needle).length - 1;
      }, 0)
    : 0;

  async function handleReplaceAll() {
    if (!findText || !projectId) return;
    pushHistory(segments);
    try {
      const res = await api.replaceInSegments(projectId, vid, findText, replaceText, caseSensitive);
      setSegments(res.segments);
      lastSavedRef.current = Object.fromEntries(
        res.segments.map((s) => [s.id, { original: s.text_original, translated: s.text_translated }])
      );
      setReplaceMsg(`${res.replacements} reemplazo(s) realizados.`);
      setTimeout(() => setReplaceMsg(null), 3000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error en buscar y reemplazar.");
    }
  }

  // --- Corrector ortográfico ---
  async function runSpellcheck() {
    if (!projectId) return;
    setSpellLoading(true);
    try {
      const { issues } = await api.spellcheck(projectId, vid, spellLanguage);
      setSpellIssues(issues);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error revisando ortografía.");
    } finally {
      setSpellLoading(false);
    }
  }

  function applySuggestion(issue: SpellcheckIssue, suggestion: string) {
    pushHistory(segments);
    setSegments((prev) =>
      prev.map((s) => {
        if (s.id !== issue.segment_id) return s;
        const pattern = new RegExp(`\\b${issue.word}\\b`, "i");
        return { ...s, text_original: s.text_original.replace(pattern, suggestion) };
      })
    );
    setSpellIssues((prev) =>
      prev ? prev.filter((i) => !(i.segment_id === issue.segment_id && i.word === issue.word)) : prev
    );
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-surface flex items-center justify-center text-slate-500 text-sm">
        Cargando transcripción...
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
          <h1 className="text-base font-semibold text-slate-100">Editor de transcripción</h1>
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
          <button
            onClick={undo}
            disabled={history.length === 0}
            title="Deshacer (Ctrl+Z)"
            className="rounded-lg border border-surface-border p-2 text-slate-400 hover:text-slate-200 disabled:opacity-30 disabled:cursor-not-allowed"
          >
            <Undo2 size={15} />
          </button>
          <button
            onClick={redo}
            disabled={future.length === 0}
            title="Rehacer (Ctrl+Y)"
            className="rounded-lg border border-surface-border p-2 text-slate-400 hover:text-slate-200 disabled:opacity-30 disabled:cursor-not-allowed"
          >
            <Redo2 size={15} />
          </button>
          <button
            onClick={() => setShowTranslation((v) => !v)}
            className={`rounded-lg border p-2 transition-colors ${showTranslation ? "border-accent text-accent" : "border-surface-border text-slate-400 hover:text-slate-200"}`}
            title="Mostrar/ocultar columna de traducción"
          >
            <Languages size={15} />
          </button>
          <button
            onClick={() => setShowSearch((v) => !v)}
            className={`rounded-lg border p-2 transition-colors ${showSearch ? "border-accent text-accent" : "border-surface-border text-slate-400 hover:text-slate-200"}`}
            title="Buscar y reemplazar"
          >
            <Search size={15} />
          </button>
          <button
            onClick={() => {
              setShowSpellcheck((v) => !v);
              if (!spellIssues) runSpellcheck();
            }}
            className={`rounded-lg border p-2 transition-colors ${showSpellcheck ? "border-accent text-accent" : "border-surface-border text-slate-400 hover:text-slate-200"}`}
            title="Revisar ortografía"
          >
            <SpellCheck2 size={15} />
          </button>
        </div>
      </header>

      {error && (
        <div className="mb-4 rounded-lg border border-red-900/50 bg-red-950/30 px-4 py-2 text-sm text-red-300">
          {error}
        </div>
      )}

      {showSearch && (
        <div className="mb-4 flex flex-wrap items-center gap-2 rounded-lg border border-surface-border bg-surface-raised px-3 py-2">
          <input
            value={findText}
            onChange={(e) => setFindText(e.target.value)}
            placeholder="Buscar..."
            className="rounded-md border border-surface-border bg-surface px-2 py-1 text-sm text-slate-200 placeholder:text-slate-600 focus:outline-none focus:ring-1 focus:ring-accent"
          />
          <input
            value={replaceText}
            onChange={(e) => setReplaceText(e.target.value)}
            placeholder="Reemplazar con..."
            className="rounded-md border border-surface-border bg-surface px-2 py-1 text-sm text-slate-200 placeholder:text-slate-600 focus:outline-none focus:ring-1 focus:ring-accent"
          />
          <label className="flex items-center gap-1.5 text-xs text-slate-400">
            <input type="checkbox" checked={caseSensitive} onChange={(e) => setCaseSensitive(e.target.checked)} />
            Mayús/minús
          </label>
          <span className="text-xs text-slate-500">{matchCount} coincidencia(s)</span>
          <button
            onClick={handleReplaceAll}
            disabled={!findText}
            className="rounded-md bg-accent hover:bg-accent-hover disabled:opacity-50 px-3 py-1 text-xs font-medium text-white transition-colors"
          >
            Reemplazar todo
          </button>
          {replaceMsg && <span className="text-xs text-emerald-400">{replaceMsg}</span>}
        </div>
      )}

      <div className="flex gap-4">
        <div
          onBlur={handleBlurAny}
          className="flex-1 rounded-xl border border-surface-border bg-surface-raised divide-y divide-surface-border overflow-hidden"
        >
          {segments.length === 0 ? (
            <p className="p-6 text-center text-sm text-slate-500">No hay segmentos para editar.</p>
          ) : (
            segments.map((seg, i) => (
              <SegmentEditorRow
                key={seg.id}
                segment={seg}
                isLast={i === segments.length - 1}
                showTranslation={showTranslation}
                onTextChange={handleTextChange}
                onTranslatedChange={handleTranslatedChange}
                onFocus={handleFocusRow}
                onMergeWithNext={handleMergeWithNext}
                onSplit={handleSplit}
              />
            ))
          )}
        </div>

        {showSpellcheck && (
          <div className="w-72 shrink-0 rounded-xl border border-surface-border bg-surface-raised p-3 h-fit">
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-xs font-semibold text-slate-300">Corrector ortográfico</h3>
              <select
                value={spellLanguage}
                onChange={(e) => {
                  setSpellLanguage(e.target.value);
                  setSpellIssues(null);
                }}
                className="rounded-md border border-surface-border bg-surface px-1.5 py-0.5 text-xs text-slate-300"
              >
                <option value="es">ES</option>
                <option value="en">EN</option>
                <option value="fr">FR</option>
                <option value="de">DE</option>
                <option value="pt">PT</option>
              </select>
            </div>

            {spellLoading ? (
              <p className="text-xs text-slate-500 flex items-center gap-1.5">
                <Loader2 size={12} className="animate-spin" /> Revisando...
              </p>
            ) : !spellIssues || spellIssues.length === 0 ? (
              <p className="text-xs text-slate-500">
                {spellIssues ? "No se encontraron errores." : "—"}
              </p>
            ) : (
              <div className="flex flex-col gap-2 max-h-[60vh] overflow-y-auto">
                {spellIssues.map((issue, idx) => (
                  <div key={`${issue.segment_id}-${issue.word}-${idx}`} className="rounded-md bg-surface px-2 py-1.5">
                    <p className="text-xs text-red-400 line-through decoration-red-500/60">{issue.word}</p>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {issue.suggestions.map((s) => (
                        <button
                          key={s}
                          onClick={() => applySuggestion(issue, s)}
                          className="rounded bg-accent/15 hover:bg-accent/30 px-1.5 py-0.5 text-xs text-accent"
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}

            <button
              onClick={runSpellcheck}
              className="mt-3 w-full rounded-md border border-surface-border py-1 text-xs text-slate-400 hover:text-slate-200"
            >
              Volver a revisar
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
