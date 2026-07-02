import { useCallback, useState } from "react";
import { UploadCloud, Loader2, AlertCircle } from "lucide-react";
import { api } from "@/utils/api";

interface Props {
  projectId: string;
  onImported: () => void;
}

interface ImportTask {
  key: string;
  filename: string;
  status: "pending" | "done" | "error";
  error?: string;
}

const hasElectronBridge = typeof window !== "undefined" && !!window.subforge;

export default function VideoDropzone({ projectId, onImported }: Props) {
  const [isDragging, setIsDragging] = useState(false);
  const [tasks, setTasks] = useState<ImportTask[]>([]);

  const importPaths = useCallback(
    async (paths: string[]) => {
      if (paths.length === 0) return;

      const initialTasks: ImportTask[] = paths.map((p) => ({
        key: p,
        filename: p.split(/[\\/]/).pop() ?? p,
        status: "pending",
      }));
      setTasks((prev) => [...prev, ...initialTasks]);

      for (const path of paths) {
        try {
          await api.importVideo(projectId, path);
          setTasks((prev) => prev.map((t) => (t.key === path ? { ...t, status: "done" } : t)));
          onImported();
        } catch (err) {
          const message = err instanceof Error ? err.message : "Error importando el video.";
          setTasks((prev) => prev.map((t) => (t.key === path ? { ...t, status: "error", error: message } : t)));
        }
      }

      // Limpia la lista de tareas completadas tras un momento, dejando
      // visibles los errores para que el usuario pueda leerlos.
      setTimeout(() => {
        setTasks((prev) => prev.filter((t) => t.status === "error"));
      }, 3000);
    },
    [projectId, onImported]
  );

  function handleDragOver(e: React.DragEvent) {
    e.preventDefault();
    setIsDragging(true);
  }

  function handleDragLeave() {
    setIsDragging(false);
  }

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setIsDragging(false);

    if (!hasElectronBridge) return;

    const files = Array.from(e.dataTransfer.files);
    const paths = files
      .map((f) => window.subforge!.getPathForFile(f))
      .filter((p): p is string => !!p);
    importPaths(paths);
  }

  async function handleSelectClick() {
    if (!hasElectronBridge) return;
    const paths = await window.subforge!.selectVideoFiles();
    importPaths(paths);
  }

  return (
    <div className="mb-6">
      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={`rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
          isDragging ? "border-accent bg-accent/5" : "border-surface-border"
        }`}
      >
        <UploadCloud size={28} className="text-slate-500 mx-auto mb-3" />
        {hasElectronBridge ? (
          <>
            <p className="text-sm text-slate-300">Arrastra videos aquí, o</p>
            <button
              onClick={handleSelectClick}
              className="mt-2 inline-flex items-center rounded-lg bg-accent hover:bg-accent-hover px-4 py-1.5 text-sm font-medium text-white transition-colors"
            >
              Seleccionar videos
            </button>
            <p className="mt-3 text-xs text-slate-600">
              mp4, mkv, avi, mov, webm, flv, m4v
            </p>
          </>
        ) : (
          <div className="flex items-center justify-center gap-2 text-sm text-amber-400">
            <AlertCircle size={16} />
            Abre la app con Electron (no solo en el navegador) para importar videos.
          </div>
        )}
      </div>

      {tasks.length > 0 && (
        <div className="mt-3 flex flex-col gap-1.5">
          {tasks.map((task) => (
            <div
              key={task.key}
              className={`flex items-center gap-2 rounded-lg px-3 py-1.5 text-xs ${
                task.status === "error"
                  ? "bg-red-950/30 text-red-300 border border-red-900/50"
                  : "bg-surface-raised text-slate-400"
              }`}
            >
              {task.status === "pending" && <Loader2 size={13} className="animate-spin shrink-0" />}
              <span className="truncate">{task.filename}</span>
              {task.status === "error" && <span className="text-red-400">— {task.error}</span>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
