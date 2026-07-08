import { useState } from "react";
import { Download, CheckCircle2, Loader2, Trash2, Gauge } from "lucide-react";
import { EngineInfo, BenchmarkResult, api, subscribeToJob } from "@/utils/api";
import { formatFileSize } from "@/utils/format";

interface Props {
  engine: EngineInfo;
  onDownload: (engineId: string) => void;
  onChanged?: () => void;
  downloading?: boolean;
}

const CATEGORY_LABELS: Record<string, string> = {
  speech: "Voz",
  translation: "Traducción",
  ocr: "OCR",
  tts: "TTS",
  diarization: "Diarización",
  denoise: "Reducción de ruido",
};

export default function EngineCard({ engine, onDownload, onChanged, downloading }: Props) {
  const isReady = engine.status === "ready" || engine.status === "loaded";
  const [deleting, setDeleting] = useState(false);
  const [benchmarking, setBenchmarking] = useState(false);
  const [benchmarkResult, setBenchmarkResult] = useState<BenchmarkResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleDelete() {
    if (!confirm(`¿Eliminar los archivos descargados de "${engine.display_name}"? Vas a tener que volver a descargarlo si lo necesitás de nuevo.`)) return;
    setDeleting(true);
    setError(null);
    try {
      await api.deleteEngine(engine.engine_id);
      onChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error eliminando el motor.");
    } finally {
      setDeleting(false);
    }
  }

  async function handleBenchmark() {
    setBenchmarking(true);
    setBenchmarkResult(null);
    setError(null);
    try {
      const { job_id } = await api.benchmarkEngine(engine.engine_id);
      const unsubscribe = subscribeToJob(job_id, async (data) => {
        if (data.status === "completed") {
          unsubscribe();
          try {
            const jobStatus = await api.getJobStatus(job_id);
            setBenchmarkResult(jobStatus.result as BenchmarkResult);
          } catch {
            /* si falla la consulta final, no es crítico */
          }
          setBenchmarking(false);
        } else if (data.status === "error") {
          unsubscribe();
          setBenchmarking(false);
          setError(data.error ?? "Error probando la velocidad.");
        }
      });
    } catch (err) {
      setBenchmarking(false);
      setError(err instanceof Error ? err.message : "Error probando la velocidad.");
    }
  }

  return (
    <div className="rounded-xl border border-surface-border bg-surface-raised p-4 flex flex-col gap-3">
      <div className="flex items-start justify-between">
        <div>
          <p className="font-medium text-slate-100">{engine.display_name}</p>
          <p className="text-xs text-slate-500">{CATEGORY_LABELS[engine.category] ?? engine.category}</p>
        </div>
        {isReady ? (
          <CheckCircle2 size={18} className="text-emerald-400 shrink-0" />
        ) : downloading ? (
          <Loader2 size={18} className="animate-spin text-accent shrink-0" />
        ) : null}
      </div>

      <p className="text-sm text-slate-400">{engine.description}</p>

      {engine.resources && (
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
          <span>
            Disco: {isReady && engine.actual_disk_bytes !== null
              ? formatFileSize(engine.actual_disk_bytes)
              : `~${engine.resources.disk_mb} MB (estimado)`}
          </span>
          <span>RAM: {(engine.resources.ram_mb / 1024).toFixed(1)} GB</span>
          <span>Velocidad: {engine.resources.relative_speed}</span>
          <span>Precisión: {engine.resources.relative_accuracy}</span>
        </div>
      )}

      {error && <p className="text-xs text-red-400">{error}</p>}
      {benchmarkResult && <p className="text-xs text-emerald-400">{benchmarkResult.detail}</p>}

      <div className="flex gap-2">
        {!isReady ? (
          <button
            onClick={() => onDownload(engine.engine_id)}
            disabled={downloading}
            className="flex-1 inline-flex items-center justify-center gap-2 rounded-lg bg-accent hover:bg-accent-hover disabled:opacity-50 disabled:cursor-not-allowed px-3 py-1.5 text-sm font-medium text-white transition-colors"
          >
            <Download size={14} />
            {downloading ? "Descargando..." : "Descargar"}
          </button>
        ) : (
          <>
            <button
              onClick={handleBenchmark}
              disabled={benchmarking}
              className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg border border-surface-border hover:border-accent/50 disabled:opacity-50 px-3 py-1.5 text-xs text-slate-300 transition-colors"
            >
              {benchmarking ? <Loader2 size={13} className="animate-spin" /> : <Gauge size={13} />}
              Probar velocidad
            </button>
            <button
              onClick={handleDelete}
              disabled={deleting}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-surface-border hover:border-red-500/50 hover:text-red-400 disabled:opacity-50 px-3 py-1.5 text-xs text-slate-400 transition-colors"
              title="Eliminar del disco"
            >
              {deleting ? <Loader2 size={13} className="animate-spin" /> : <Trash2 size={13} />}
            </button>
          </>
        )}
      </div>
    </div>
  );
}
