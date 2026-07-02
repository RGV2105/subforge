import { FolderOpen, Trash2 } from "lucide-react";
import { ProjectManifest } from "@/utils/api";

interface Props {
  projects: ProjectManifest[];
  onOpen: (projectId: string) => void;
  onDelete: (projectId: string) => void;
}

function formatRelativeDate(iso: string): string {
  const date = new Date(iso);
  const diffMs = Date.now() - date.getTime();
  const diffMin = Math.floor(diffMs / 60000);
  if (diffMin < 1) return "hace un momento";
  if (diffMin < 60) return `hace ${diffMin} min`;
  const diffH = Math.floor(diffMin / 60);
  if (diffH < 24) return `hace ${diffH} h`;
  const diffD = Math.floor(diffH / 24);
  return `hace ${diffD} d`;
}

export default function RecentProjectsList({ projects, onOpen, onDelete }: Props) {
  if (projects.length === 0) {
    return (
      <p className="text-sm text-slate-500">
        Todavía no tienes proyectos. Crea uno nuevo para empezar.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-2">
      {projects.map((project) => (
        <div
          key={project.project_id}
          className="group flex items-center justify-between rounded-lg border border-surface-border bg-surface-raised px-4 py-3 hover:border-accent/50 transition-colors"
        >
          <button
            onClick={() => onOpen(project.project_id)}
            className="flex items-center gap-3 flex-1 text-left"
          >
            <FolderOpen size={18} className="text-accent shrink-0" />
            <div>
              <p className="text-sm font-medium text-slate-100">{project.name}</p>
              <p className="text-xs text-slate-500">Actualizado {formatRelativeDate(project.updated_at)}</p>
            </div>
          </button>
          <button
            onClick={() => onDelete(project.project_id)}
            className="opacity-0 group-hover:opacity-100 text-slate-500 hover:text-red-400 transition-opacity p-1.5"
            title="Eliminar proyecto"
          >
            <Trash2 size={16} />
          </button>
        </div>
      ))}
    </div>
  );
}
