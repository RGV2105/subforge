import { Download, CheckCircle2, Loader2 } from "lucide-react";
import { EngineInfo } from "@/utils/api";

interface Props {
  engine: EngineInfo;
  onDownload: (engineId: string) => void;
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

export default function EngineCard({ engine, onDownload, downloading }: Props) {
  const isReady = engine.status === "ready" || engine.status === "loaded";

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
          <span>Disco: {engine.resources.disk_mb} MB</span>
          <span>RAM: {(engine.resources.ram_mb / 1024).toFixed(1)} GB</span>
          <span>Velocidad: {engine.resources.relative_speed}</span>
          <span>Precisión: {engine.resources.relative_accuracy}</span>
        </div>
      )}

      {!isReady && (
        <button
          onClick={() => onDownload(engine.engine_id)}
          disabled={downloading}
          className="mt-1 inline-flex items-center justify-center gap-2 rounded-lg bg-accent hover:bg-accent-hover disabled:opacity-50 disabled:cursor-not-allowed px-3 py-1.5 text-sm font-medium text-white transition-colors"
        >
          <Download size={14} />
          {downloading ? "Descargando..." : "Descargar"}
        </button>
      )}
    </div>
  );
}
