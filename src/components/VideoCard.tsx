import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Trash2, Film, AudioLines, Loader2, CheckCircle2, ChevronDown, Captions, Play, FileVideo } from "lucide-react";
import { VideoInfo, api, subscribeToJob } from "@/utils/api";
import { formatDuration, formatFileSize } from "@/utils/format";
import TranscriptionPanel from "@/components/TranscriptionPanel";
import TranslationPanel from "@/components/TranslationPanel";
import OcrPanel from "@/components/OcrPanel";

interface Props {
  projectId: string;
  video: VideoInfo;
  downloadedSpeechModels: string[];
  downloadedTranslationModels: string[];
  downloadedOcrModels: string[];
  onDelete: (videoId: number) => void;
  onUpdated: () => void;
}

const SAMPLE_RATES = [8000, 16000, 22050, 44100, 48000];

export default function VideoCard({
  projectId,
  video,
  downloadedSpeechModels,
  downloadedTranslationModels,
  downloadedOcrModels,
  onDelete,
  onUpdated,
}: Props) {
  const navigate = useNavigate();
  const [showAudioConfig, setShowAudioConfig] = useState(false);
  const [sampleRate, setSampleRate] = useState(video.audio_sample_rate ?? 16000);
  const [channels, setChannels] = useState(video.audio_channels ?? 1);
  const [extracting, setExtracting] = useState(false);
  const [progress, setProgress] = useState<{ pct: number; msg: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const hasAudio = !!video.audio_extracted_path;

  async function handleExtractAudio() {
    setExtracting(true);
    setError(null);
    setProgress({ pct: 0, msg: "Iniciando..." });
    try {
      const { job_id } = await api.extractAudio(projectId, video.id, sampleRate, channels);
      const unsubscribe = subscribeToJob(job_id, (data) => {
        setProgress({ pct: data.progress, msg: data.message });
        if (data.status === "completed") {
          unsubscribe();
          setExtracting(false);
          setShowAudioConfig(false);
          onUpdated();
        } else if (data.status === "error") {
          unsubscribe();
          setExtracting(false);
          setError(data.error ?? "Error extrayendo el audio.");
        }
      });
    } catch (err) {
      setExtracting(false);
      setError(err instanceof Error ? err.message : "Error extrayendo el audio.");
    }
  }

  return (
    <div className="group relative rounded-xl border border-surface-border bg-surface-raised overflow-hidden">
      <div className="aspect-video bg-black/40 flex items-center justify-center">
        {video.has_thumbnail ? (
          <img
            src={api.thumbnailUrl(projectId, video.id)}
            alt={video.filename}
            className="w-full h-full object-cover"
          />
        ) : (
          <Film size={28} className="text-slate-600" />
        )}
      </div>

      <button
        onClick={() => onDelete(video.id)}
        className="absolute top-2 right-2 opacity-0 group-hover:opacity-100 rounded-lg bg-black/60 hover:bg-red-900/80 p-1.5 text-slate-200 transition-opacity"
        title="Quitar del proyecto"
      >
        <Trash2 size={14} />
      </button>

      <div className="p-3">
        <p className="text-sm font-medium text-slate-100 truncate" title={video.filename}>
          {video.filename}
        </p>
        <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-slate-500">
          <span>{formatDuration(video.duration_seconds)}</span>
          {video.resolution && <span>{video.resolution}</span>}
          {video.fps && <span>{video.fps} fps</span>}
          {video.codec && <span className="uppercase">{video.codec}</span>}
          {video.size_bytes !== null && <span>{formatFileSize(video.size_bytes)}</span>}
        </div>

        <div className="mt-3 border-t border-surface-border pt-3">
          {hasAudio && !extracting ? (
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-xs text-emerald-400">
                <CheckCircle2 size={13} />
                Audio extraído ({video.audio_sample_rate}Hz, {video.audio_channels === 1 ? "mono" : "estéreo"})
              </div>
              <button
                onClick={() => setShowAudioConfig((v) => !v)}
                className="text-xs text-slate-500 hover:text-slate-300"
              >
                Re-extraer
              </button>
            </div>
          ) : extracting ? (
            <div className="flex items-center gap-2 text-xs text-accent">
              <Loader2 size={13} className="animate-spin" />
              {progress?.msg ?? "Extrayendo..."} {progress ? `— ${Math.round(progress.pct)}%` : ""}
            </div>
          ) : (
            <button
              onClick={() => setShowAudioConfig((v) => !v)}
              className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-slate-200"
            >
              <AudioLines size={13} />
              Extraer audio
              <ChevronDown size={12} className={showAudioConfig ? "rotate-180 transition-transform" : "transition-transform"} />
            </button>
          )}

          {error && <p className="mt-1.5 text-xs text-red-400">{error}</p>}

          {showAudioConfig && !extracting && (
            <div className="mt-2 flex flex-col gap-2">
              <div className="flex gap-2">
                <select
                  value={sampleRate}
                  onChange={(e) => setSampleRate(Number(e.target.value))}
                  className="flex-1 rounded-md border border-surface-border bg-surface px-2 py-1 text-xs text-slate-200"
                >
                  {SAMPLE_RATES.map((rate) => (
                    <option key={rate} value={rate}>{rate} Hz</option>
                  ))}
                </select>
                <select
                  value={channels}
                  onChange={(e) => setChannels(Number(e.target.value))}
                  className="flex-1 rounded-md border border-surface-border bg-surface px-2 py-1 text-xs text-slate-200"
                >
                  <option value={1}>Mono</option>
                  <option value={2}>Estéreo</option>
                </select>
              </div>
              <button
                onClick={handleExtractAudio}
                className="rounded-md bg-accent hover:bg-accent-hover px-3 py-1.5 text-xs font-medium text-white transition-colors"
              >
                {hasAudio ? "Re-extraer con esta configuración" : "Extraer"}
              </button>
            </div>
          )}
        </div>

        {hasAudio && (
          <TranscriptionPanel
            projectId={projectId}
            video={video}
            downloadedModels={downloadedSpeechModels}
            onUpdated={onUpdated}
          />
        )}

        {video.segment_count > 0 && (
          <TranslationPanel
            projectId={projectId}
            video={video}
            downloadedModels={downloadedTranslationModels}
            onUpdated={onUpdated}
          />
        )}

        <OcrPanel
          projectId={projectId}
          video={video}
          downloadedModels={downloadedOcrModels}
          downloadedTranslationModels={downloadedTranslationModels}
          onUpdated={onUpdated}
        />

        <div className="mt-3 border-t border-surface-border pt-3 flex items-center gap-4">
          <button
            onClick={() => navigate(`/project/${projectId}/video/${video.id}/preview`)}
            className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-slate-200"
          >
            <Play size={13} />
            Vista previa
          </button>
          {(video.segment_count > 0 || video.ocr_detection_count > 0) && (
            <>
              <button
                onClick={() => navigate(`/project/${projectId}/video/${video.id}/subtitles`)}
                className="flex items-center gap-1.5 text-xs text-accent hover:text-accent-hover"
              >
                <Captions size={13} />
                Generar subtítulos
              </button>
              <button
                onClick={() => navigate(`/project/${projectId}/video/${video.id}/export`)}
                className="flex items-center gap-1.5 text-xs text-accent hover:text-accent-hover"
              >
                <FileVideo size={13} />
                Exportar video
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
