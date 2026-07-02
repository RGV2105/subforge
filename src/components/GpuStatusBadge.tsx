import { Cpu, Zap, WifiOff } from "lucide-react";
import { GpuInfo } from "@/utils/api";

interface Props {
  online: boolean;
  gpu: GpuInfo | null;
}

export default function GpuStatusBadge({ online, gpu }: Props) {
  if (!online) {
    return (
      <div className="flex items-center gap-2 rounded-lg border border-red-900/50 bg-red-950/30 px-3 py-2 text-sm text-red-300">
        <WifiOff size={16} />
        Backend desconectado
      </div>
    );
  }

  const isGpu = gpu?.device === "cuda" || gpu?.device === "rocm";

  return (
    <div className="flex items-center gap-2 rounded-lg border border-surface-border bg-surface-raised px-3 py-2 text-sm">
      {isGpu ? <Zap size={16} className="text-accent" /> : <Cpu size={16} className="text-slate-400" />}
      <span className="text-slate-200">
        {isGpu ? gpu?.name ?? "GPU" : "CPU"}
      </span>
      {gpu?.vram_total_mb && (
        <span className="text-slate-500">· {Math.round(gpu.vram_total_mb / 1024)} GB VRAM</span>
      )}
    </div>
  );
}
