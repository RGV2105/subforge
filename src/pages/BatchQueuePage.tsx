import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { ArrowLeft, Play, Pause, RotateCcw, X, Trash2, Layers } from "lucide-react";
import { api, BatchQueueInfo, VideoInfo } from "@/utils/api";

const STEP_OPTIONS: { value: string; label: string }[] = [
  { value: "extract_audio", label: "Extraer audio" },
  { value: "transcribe", label: "Transcribir" },
  { value: "translate", label: "Traducir" },
  { value: "export_subtitles", label: "Exportar subtítulos" },
  { value: "export_video", label: "Exportar video con subtítulos" },
];

const STATUS_LABELS: Record<string, string> = {
  pending: "Pendiente",
  running: "Procesando",
  paused: "Pausada",
  completed: "Completada",
  cancelled: "Cancelada",
};

const ITEM_STATUS_LABELS: Record<string, string> = {
  pending: "Pendiente",
  processing: "Procesando",
  completed: "Completado",
  error: "Error",
};

export default function BatchQueuePage() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();

  const [videos, setVideos] = useState<VideoInfo[]>([]);
  const [selectedVideoIds, setSelectedVideoIds] = useState<number[]>([]);
  const [selectedSteps, setSelectedSteps] = useState<string[]>(["extract_audio", "transcribe"]);
  const [queueName, setQueueName] = useState("Lote 1");

  const [modelSize, setModelSize] = useState("small");
  const [targetLanguage, setTargetLanguage] = useState("en");

  const [queues, setQueues] = useState<BatchQueueInfo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef<number | null>(null);

  const loadVideos = useCallback(async () => {
    if (!projectId) return;
    const { videos } = await api.listVideos(projectId);
    setVideos(videos);
  }, [projectId]);

  const loadQueues = useCallback(async () => {
    if (!projectId) return;
    try {
      const { queues } = await api.listBatchQueues(projectId);
      setQueues(queues);
    } catch (err) {
      console.error(err);
    }
  }, [projectId]);

  useEffect(() => {
    loadVideos();
    loadQueues();
  }, [loadVideos, loadQueues]);

  useEffect(() => {
    const anyRunning = queues.some((q) => q.status === "running");
    if (anyRunning && !pollRef.current) {
      pollRef.current = window.setInterval(loadQueues, 1500);
    } else if (!anyRunning && pollRef.current) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
    return () => {
      if (pollRef.current) {
        window.clearInterval(pollRef.current);
        pollRef.current = null;
      }
    };
  }, [queues, loadQueues]);

  function toggleVideo(id: number) {
    setSelectedVideoIds((prev) => (prev.includes(id) ? prev.filter((v) => v !== id) : [...prev, id]));
  }

  function toggleStep(step: string) {
    setSelectedSteps((prev) => (prev.includes(step) ? prev.filter((s) => s !== step) : [...prev, step]));
  }

  async function handleCreateQueue() {
    if (!projectId || selectedVideoIds.length === 0 || selectedSteps.length === 0) return;
    setError(null);
    try {
      const orderedSteps = STEP_OPTIONS.map((s) => s.value).filter((s) => selectedSteps.includes(s));
      const config = {
        model_size: modelSize,
        target_language: targetLanguage,
        source_language: "es",
        translation_engine_id: "nllb-200-distilled-600m",
      };
      await api.createBatchQueue(projectId, queueName, selectedVideoIds, orderedSteps, config);
      setSelectedVideoIds([]);
      loadQueues();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error creando la cola.");
    }
  }

  async function handleStart(queueId: number) {
    if (!projectId) return;
    await api.startBatchQueue(projectId, queueId);
    loadQueues();
  }

  async function handlePause(queueId: number) {
    if (!projectId) return;
    await api.pauseBatchQueue(projectId, queueId);
    setTimeout(loadQueues, 500);
  }

  async function handleResume(queueId: number) {
    if (!projectId) return;
    await api.resumeBatchQueue(projectId, queueId);
    loadQueues();
  }

  async function handleCancel(queueId: number) {
    if (!projectId) return;
    await api.cancelBatchQueue(projectId, queueId);
    setTimeout(loadQueues, 500);
  }

  async function handleDelete(queueId: number) {
    if (!projectId) return;
    if (!confirm("¿Eliminar esta cola?")) return;
    await api.deleteBatchQueue(projectId, queueId);
    loadQueues();
  }

  function videoName(videoId: number): string {
    return videos.find((v) => v.id === videoId)?.filename ?? `Video ${videoId}`;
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
        <h1 className="text-base font-semibold text-slate-100">Procesamiento por lotes</h1>
      </header>

      {error && (
        <div className="mb-4 rounded-lg border border-red-900/50 bg-red-950/30 px-4 py-2 text-sm text-red-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-8">
        <div className="rounded-xl border border-surface-border bg-surface-raised p-5 flex flex-col gap-4 h-fit">
          <div>
            <label className="block text-xs text-slate-500 mb-1">Nombre de la cola</label>
            <input
              value={queueName}
              onChange={(e) => setQueueName(e.target.value)}
              className="w-full rounded-md border border-surface-border bg-surface px-2 py-1.5 text-sm text-slate-200"
            />
          </div>

          <div>
            <p className="text-xs text-slate-500 mb-2">Videos a procesar</p>
            <div className="flex flex-col gap-1 max-h-40 overflow-y-auto">
              {videos.length === 0 ? (
                <p className="text-sm text-slate-600">No hay videos en este proyecto.</p>
              ) : (
                videos.map((v) => (
                  <label key={v.id} className="flex items-center gap-2 text-sm text-slate-300">
                    <input
                      type="checkbox"
                      checked={selectedVideoIds.includes(v.id)}
                      onChange={() => toggleVideo(v.id)}
                    />
                    {v.filename}
                  </label>
                ))
              )}
            </div>
          </div>

          <div>
            <p className="text-xs text-slate-500 mb-2">Pasos a ejecutar, en orden</p>
            <div className="flex flex-col gap-1">
              {STEP_OPTIONS.map((step) => (
                <label key={step.value} className="flex items-center gap-2 text-sm text-slate-300">
                  <input
                    type="checkbox"
                    checked={selectedSteps.includes(step.value)}
                    onChange={() => toggleStep(step.value)}
                  />
                  {step.label}
                </label>
              ))}
            </div>
          </div>

          {selectedSteps.includes("transcribe") && (
            <div>
              <label className="block text-xs text-slate-500 mb-1">Modelo de transcripción</label>
              <select
                value={modelSize}
                onChange={(e) => setModelSize(e.target.value)}
                className="w-full rounded-md border border-surface-border bg-surface px-2 py-1.5 text-sm text-slate-200"
              >
                {["tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"].map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>
          )}

          {selectedSteps.includes("translate") && (
            <div>
              <label className="block text-xs text-slate-500 mb-1">Idioma de destino</label>
              <select
                value={targetLanguage}
                onChange={(e) => setTargetLanguage(e.target.value)}
                className="w-full rounded-md border border-surface-border bg-surface px-2 py-1.5 text-sm text-slate-200"
              >
                {["en", "es", "pt", "fr", "de"].map((l) => (
                  <option key={l} value={l}>{l}</option>
                ))}
              </select>
            </div>
          )}

          <button
            onClick={handleCreateQueue}
            disabled={selectedVideoIds.length === 0 || selectedSteps.length === 0}
            className="rounded-lg bg-accent hover:bg-accent-hover disabled:opacity-50 px-4 py-2 text-sm font-medium text-white transition-colors"
          >
            Crear cola ({selectedVideoIds.length} video{selectedVideoIds.length !== 1 ? "s" : ""})
          </button>
        </div>

        <div className="rounded-xl border border-dashed border-surface-border bg-surface-raised/50 p-5 text-sm text-slate-500">
          <div className="flex items-center gap-2 mb-2 text-slate-300">
            <Layers size={15} />
            <p className="font-medium">Cómo funciona</p>
          </div>
          <p>
            Cada video seleccionado pasa por todos los pasos marcados, en orden, uno detrás
            del otro. La cola queda guardada en el proyecto — si cerrás la app a mitad de
            camino, al reabrir podés reanudarla y no vuelve a procesar lo que ya se completó.
          </p>
        </div>
      </div>

      <h2 className="text-sm font-semibold text-slate-200 mb-3">Colas</h2>
      {queues.length === 0 ? (
        <p className="text-sm text-slate-500">Todavía no creaste ninguna cola.</p>
      ) : (
        <div className="flex flex-col gap-4">
          {queues.map((q) => (
            <div key={q.id} className="rounded-xl border border-surface-border bg-surface-raised p-4">
              <div className="flex items-center justify-between mb-3">
                <div>
                  <p className="text-sm font-medium text-slate-100">{q.name}</p>
                  <p className="text-xs text-slate-500">
                    {STATUS_LABELS[q.status] ?? q.status} · {q.steps.join(" → ")}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {q.status === "pending" && (
                    <button onClick={() => handleStart(q.id)} className="rounded-md p-1.5 text-emerald-400 hover:bg-surface" title="Iniciar">
                      <Play size={15} />
                    </button>
                  )}
                  {q.status === "running" && (
                    <button onClick={() => handlePause(q.id)} className="rounded-md p-1.5 text-amber-400 hover:bg-surface" title="Pausar">
                      <Pause size={15} />
                    </button>
                  )}
                  {q.status === "paused" && (
                    <button onClick={() => handleResume(q.id)} className="rounded-md p-1.5 text-emerald-400 hover:bg-surface" title="Reanudar">
                      <RotateCcw size={15} />
                    </button>
                  )}
                  {(q.status === "running" || q.status === "paused") && (
                    <button onClick={() => handleCancel(q.id)} className="rounded-md p-1.5 text-red-400 hover:bg-surface" title="Cancelar">
                      <X size={15} />
                    </button>
                  )}
                  <button onClick={() => handleDelete(q.id)} className="rounded-md p-1.5 text-slate-500 hover:text-red-400" title="Eliminar">
                    <Trash2 size={15} />
                  </button>
                </div>
              </div>

              <div className="flex flex-col gap-1">
                {q.items.map((item) => (
                  <div key={item.id} className="flex items-center justify-between rounded-md bg-surface px-3 py-1.5 text-sm">
                    <span className="text-slate-300 truncate">{videoName(item.video_id)}</span>
                    <span
                      className={`text-xs shrink-0 ml-2 ${
                        item.status === "error" ? "text-red-400" :
                        item.status === "completed" ? "text-emerald-400" :
                        item.status === "processing" ? "text-accent" : "text-slate-500"
                      }`}
                    >
                      {item.status === "processing" && item.current_step
                        ? `${ITEM_STATUS_LABELS[item.status]} (${item.current_step})`
                        : ITEM_STATUS_LABELS[item.status] ?? item.status}
                    </span>
                  </div>
                ))}
                {q.items.some((it) => it.status === "error") && (
                  <p className="text-xs text-red-400 mt-1">
                    {q.items.find((it) => it.error)?.error}
                  </p>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
