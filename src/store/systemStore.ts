import { create } from "zustand";
import { api, GpuInfo, EngineInfo } from "@/utils/api";

interface SystemState {
  backendOnline: boolean;
  gpu: GpuInfo | null;
  engines: EngineInfo[];
  loading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
}

export const useSystemStore = create<SystemState>((set) => ({
  backendOnline: false,
  gpu: null,
  engines: [],
  loading: true,
  error: null,

  refresh: async () => {
    set({ loading: true, error: null });
    try {
      const health = await api.health();
      const { engines } = await api.listEngines();
      set({
        backendOnline: true,
        gpu: health.gpu,
        engines,
        loading: false,
      });
    } catch (err) {
      set({
        backendOnline: false,
        loading: false,
        error: err instanceof Error ? err.message : "Error desconocido conectando con el backend.",
      });
    }
  },
}));
