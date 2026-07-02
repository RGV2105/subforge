import { create } from "zustand";
import { api, ProjectManifest } from "@/utils/api";

interface ProjectState {
  projects: ProjectManifest[];
  activeProject: ProjectManifest | null;
  loading: boolean;
  error: string | null;

  refreshProjects: () => Promise<void>;
  createProject: (name: string) => Promise<ProjectManifest>;
  openProject: (projectId: string) => Promise<void>;
  closeProject: () => void;
  deleteProject: (projectId: string) => Promise<void>;
}

export const useProjectStore = create<ProjectState>((set, get) => ({
  projects: [],
  activeProject: null,
  loading: false,
  error: null,

  refreshProjects: async () => {
    set({ loading: true, error: null });
    try {
      const { projects } = await api.listProjects();
      set({ projects, loading: false });
    } catch (err) {
      set({ loading: false, error: err instanceof Error ? err.message : "Error listando proyectos." });
    }
  },

  createProject: async (name: string) => {
    const manifest = await api.createProject(name);
    set({ activeProject: manifest });
    await get().refreshProjects();
    return manifest;
  },

  openProject: async (projectId: string) => {
    const manifest = await api.getProject(projectId);
    set({ activeProject: manifest });
  },

  closeProject: () => set({ activeProject: null }),

  deleteProject: async (projectId: string) => {
    await api.deleteProject(projectId);
    if (get().activeProject?.project_id === projectId) {
      set({ activeProject: null });
    }
    await get().refreshProjects();
  },
}));
