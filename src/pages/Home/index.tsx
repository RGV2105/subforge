import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FolderOpen, FilePlus2, Settings, Boxes, ArrowRight } from "lucide-react";
import { useSystemStore } from "@/store/systemStore";
import { useProjectStore } from "@/store/projectStore";
import GpuStatusBadge from "@/components/GpuStatusBadge";
import CreateProjectModal from "@/components/CreateProjectModal";
import RecentProjectsList from "@/components/RecentProjectsList";

export default function Home() {
  const navigate = useNavigate();
  const { backendOnline, gpu, engines, loading, error, refresh } = useSystemStore();
  const { projects, refreshProjects, createProject, deleteProject } = useProjectStore();

  const [showCreateModal, setShowCreateModal] = useState(false);

  useEffect(() => {
    refresh();
    refreshProjects();
  }, [refresh, refreshProjects]);

  async function handleCreateProject(name: string) {
    const manifest = await createProject(name);
    navigate(`/project/${manifest.project_id}`);
  }

  async function handleDeleteProject(projectId: string) {
    if (!confirm("¿Eliminar este proyecto? Esta acción no se puede deshacer.")) return;
    await deleteProject(projectId);
  }

  const installedCount = engines.filter((e) => e.status === "ready" || e.status === "loaded").length;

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
        <button
          onClick={() => navigate("/models")}
          className="w-full flex items-center justify-between rounded-xl border border-surface-border bg-surface-raised p-5 hover:border-accent/60 transition-colors text-left"
        >
          <div className="flex items-center gap-3">
            <Boxes size={22} className="text-accent" />
            <div>
              <p className="font-medium text-slate-100">Gestor de modelos IA</p>
              <p className="text-xs text-slate-500 mt-0.5">
                {loading ? "cargando..." : `${installedCount} de ${engines.length} motores instalados`}
                {" — "}descargar, eliminar y probar velocidad
              </p>
            </div>
          </div>
          <ArrowRight size={18} className="text-slate-500" />
        </button>
      </section>

      {showCreateModal && (
        <CreateProjectModal onClose={() => setShowCreateModal(false)} onCreate={handleCreateProject} />
      )}
    </div>
  );
}
