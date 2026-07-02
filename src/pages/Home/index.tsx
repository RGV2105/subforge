import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FolderOpen, FilePlus2, Settings, Boxes } from "lucide-react";
import { useSystemStore } from "@/store/systemStore";
import { useProjectStore } from "@/store/projectStore";
import GpuStatusBadge from "@/components/GpuStatusBadge";
import EngineCard from "@/components/EngineCard";
import CreateProjectModal from "@/components/CreateProjectModal";
import RecentProjectsList from "@/components/RecentProjectsList";
import { api, subscribeToJob } from "@/utils/api";

export default function Home() {
  const navigate = useNavigate();
  const { backendOnline, gpu, engines, loading, error, refresh } = useSystemStore();
  const { projects, refreshProjects, createProject, deleteProject } = useProjectStore();

  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [downloadProgress, setDownloadProgress] = useState<{ pct: number; msg: string } | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(false);

  useEffect(() => {
    refresh();
    refreshProjects();
  }, [refresh, refreshProjects]);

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
          refresh();
        }
      });
    } catch (err) {
      console.error(err);
      setDownloadingId(null);
    }
  }

  async function handleCreateProject(name: string) {
    const manifest = await createProject(name);
    navigate(`/project/${manifest.project_id}`);
  }

  async function handleDeleteProject(projectId: string) {
    if (!confirm("¿Eliminar este proyecto? Esta acción no se puede deshacer.")) return;
    await deleteProject(projectId);
  }

  return (
    <div className="min-h-screen bg-surface px-8 py-10">
      <header className="flex items-center justify-between mb-10">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-accent flex items-center justify-center font-bold text-white">
            S
          </div>
          <div>
            <h1 className="text-lg font-semibold text-slate-100">SubForge</h1>
            <p className="text-xs text-slate-500">Subtitulación y traducción de video con IA · 100% local</p>
          </div>
        </div>
        <GpuStatusBadge online={backendOnline} gpu={gpu} />
      </header>

      {error && (
        <div className="mb-8 rounded-lg border border-red-900/50 bg-red-950/30 px-4 py-3 text-sm text-red-300">
          No se pudo conectar con el backend: {error}
          <br />
          <span className="text-red-400/70">
            ¿Corriste <code>npm run dev:backend</code> en otra terminal?
          </span>
        </div>
      )}

      <section className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-12">
        <button
          onClick={() => setShowCreateModal(true)}
          className="group text-left rounded-xl border border-surface-border bg-surface-raised p-5 hover:border-accent/60 transition-colors"
        >
          <FilePlus2 size={22} className="text-accent mb-3" />
          <p className="font-medium text-slate-100">Nuevo proyecto</p>
          <p className="text-xs text-slate-500 mt-1">Importa un video y empieza a subtitular.</p>
        </button>

        <div className="rounded-xl border border-surface-border bg-surface-raised p-5 opacity-60 cursor-not-allowed">
          <FolderOpen size={22} className="text-slate-500 mb-3" />
          <p className="font-medium text-slate-300">Abrir proyecto</p>
          <p className="text-xs text-slate-500 mt-1">Usa el historial de abajo por ahora.</p>
        </div>

        <div className="rounded-xl border border-surface-border bg-surface-raised p-5 opacity-60 cursor-not-allowed">
          <Settings size={22} className="text-slate-500 mb-3" />
          <p className="font-medium text-slate-300">Configuración</p>
          <p className="text-xs text-slate-500 mt-1">Disponible en una fase próxima.</p>
        </div>
      </section>

      <section className="mb-12">
        <h2 className="text-sm font-semibold text-slate-200 mb-4">Proyectos recientes</h2>
        <RecentProjectsList
          projects={projects}
          onOpen={(id) => navigate(`/project/${id}`)}
          onDelete={handleDeleteProject}
        />
      </section>

      <section>
        <div className="flex items-center gap-2 mb-4">
          <Boxes size={18} className="text-slate-400" />
          <h2 className="text-sm font-semibold text-slate-200">Motores de IA disponibles</h2>
          <span className="text-xs text-slate-500">
            ({loading ? "cargando..." : `${engines.length} registrados`})
          </span>
        </div>

        {downloadingId && downloadProgress && (
          <div className="mb-4 rounded-lg border border-accent/40 bg-accent/10 px-4 py-2 text-sm text-slate-200">
            {downloadProgress.msg} — {Math.round(downloadProgress.pct)}%
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {engines.map((engine) => (
            <EngineCard
              key={engine.engine_id}
              engine={engine}
              onDownload={handleDownload}
              downloading={downloadingId === engine.engine_id}
            />
          ))}
          {!loading && engines.length === 0 && (
            <p className="text-sm text-slate-500 col-span-full">
              No hay motores registrados todavía. Revisa los logs del backend.
            </p>
          )}
        </div>
      </section>

      {showCreateModal && (
        <CreateProjectModal onClose={() => setShowCreateModal(false)} onCreate={handleCreateProject} />
      )}
    </div>
  );
}
