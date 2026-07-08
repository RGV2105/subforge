import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, HardDrive } from "lucide-react";
import { api, EngineInfo, subscribeToJob } from "@/utils/api";
import EngineCard from "@/components/EngineCard";
import { formatFileSize } from "@/utils/format";

const CATEGORY_OPTIONS: { value: string; label: string }[] = [
  { value: "all", label: "Todos" },
  { value: "speech", label: "Voz" },
  { value: "translation", label: "Traducción" },
  { value: "ocr", label: "OCR" },
];

export default function ModelManager() {
  const navigate = useNavigate();
  const [engines, setEngines] = useState<EngineInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [category, setCategory] = useState("all");
  const [onlyInstalled, setOnlyInstalled] = useState(false);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [downloadProgress, setDownloadProgress] = useState<{ pct: number; msg: string } | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { engines } = await api.listEngines();
      setEngines(engines);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleDownload(engineId: string) {
    setDownloadingId(engineId);
    setDownloadProgress({ pct: 0, msg: "Iniciando..." });
    try {
      const { job_id } = await api.downloadEngine(engineId);
      const unsubscribe = subscribeToJob(job_id, (data) => {
        setDownloadProgress({ pct: data.progress, msg: data.message });
        if (data.status === "completed" || data.status === "error") {
          unsubscribe();
          setDownloadingId(null);
          load();
        }
      });
    } catch (err) {
      console.error(err);
      setDownloadingId(null);
    }
  }

  const filtered = engines.filter((e) => {
    if (category !== "all" && e.category !== category) return false;
    if (onlyInstalled && e.status !== "ready" && e.status !== "loaded") return false;
    return true;
  });

  const totalDiskBytes = engines.reduce((acc, e) => acc + (e.actual_disk_bytes ?? 0), 0);
  const installedCount = engines.filter((e) => e.status === "ready" || e.status === "loaded").length;

  return (
    <div className="min-h-screen bg-surface px-8 py-8">
      <header className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-4">
          <button onClick={() => navigate("/")} className="text-slate-400 hover:text-slate-200 transition-colors">
            <ArrowLeft size={20} />
          </button>
          <h1 className="text-base font-semibold text-slate-100">Gestor de modelos IA</h1>
        </div>
        <div className="flex items-center gap-2 rounded-lg border border-surface-border bg-surface-raised px-3 py-2 text-sm text-slate-300">
          <HardDrive size={15} className="text-slate-500" />
          {installedCount} instalado{installedCount !== 1 ? "s" : ""} · {formatFileSize(totalDiskBytes)}
        </div>
      </header>

      <div className="flex items-center gap-4 mb-6">
        <div className="flex gap-1">
          {CATEGORY_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              onClick={() => setCategory(opt.value)}
              className={`rounded-lg px-3 py-1.5 text-sm transition-colors ${
                category === opt.value ? "bg-accent text-white" : "border border-surface-border text-slate-400"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm text-slate-400">
          <input type="checkbox" checked={onlyInstalled} onChange={(e) => setOnlyInstalled(e.target.checked)} />
          Solo instalados
        </label>
      </div>

      {downloadingId && downloadProgress && (
        <div className="mb-4 rounded-lg border border-accent/40 bg-accent/10 px-4 py-2 text-sm text-slate-200">
          {downloadProgress.msg} — {Math.round(downloadProgress.pct)}%
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Cargando motores...</p>
      ) : filtered.length === 0 ? (
        <p className="text-sm text-slate-500">No hay motores que coincidan con este filtro.</p>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((engine) => (
            <EngineCard
              key={engine.engine_id}
              engine={engine}
              onDownload={handleDownload}
              onChanged={load}
              downloading={downloadingId === engine.engine_id}
            />
          ))}
        </div>
      )}
    </div>
  );
}
