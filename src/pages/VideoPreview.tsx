import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { ArrowLeft, StepBack, StepForward, Languages } from "lucide-react";
import { api, DEFAULT_SUBTITLE_RULES, SubtitleCuePreview, VideoInfo } from "@/utils/api";

function formatTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = (seconds % 60).toFixed(1);
  return `${m}:${s.padStart(4, "0")}`;
}

export default function VideoPreview() {
  const { projectId, videoId } = useParams<{ projectId: string; videoId: string }>();
  const navigate = useNavigate();
  const vid = Number(videoId);

  const videoRef = useRef<HTMLVideoElement>(null);
  const [video, setVideo] = useState<VideoInfo | null>(null);
  const [source, setSource] = useState<"original" | "translated">("original");
  const [includeOcr, setIncludeOcr] = useState(false);
  const [vttUrl, setVttUrl] = useState<string | null>(null);
  const [cues, setCues] = useState<SubtitleCuePreview[]>([]);
  const [currentTime, setCurrentTime] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadVideoInfo = useCallback(async () => {
    if (!projectId) return;
    try {
      const { videos } = await api.listVideos(projectId);
      const found = videos.find((v) => v.id === vid) ?? null;
      setVideo(found);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error cargando el video.");
    }
  }, [projectId, vid]);

  const loadSubtitles = useCallback(async () => {
    if (!projectId) return;
    setLoading(true);
    setError(null);
    try {
      const preview = await api.previewSubtitles(projectId, vid, source, includeOcr, DEFAULT_SUBTITLE_RULES);
      setCues(preview.cues);

      if (preview.cue_count > 0) {
        const exported = await api.exportSubtitles(projectId, vid, "vtt", source, includeOcr, DEFAULT_SUBTITLE_RULES);
        setVttUrl(`${api.subtitleDownloadUrl(projectId, vid, exported.filename)}?t=${Date.now()}`);
      } else {
        setVttUrl(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error generando los subtítulos para la vista previa.");
    } finally {
      setLoading(false);
    }
  }, [projectId, vid, source, includeOcr]);

  useEffect(() => {
    loadVideoInfo();
  }, [loadVideoInfo]);

  useEffect(() => {
    loadSubtitles();
  }, [loadSubtitles]);

  useEffect(() => {
    const el = videoRef.current;
    if (!el || !vttUrl) return;
    const tracks = el.textTracks;
    if (tracks.length > 0) {
      tracks[0].mode = "showing";
    }
  }, [vttUrl]);

  function handleTimeUpdate() {
    if (videoRef.current) {
      setCurrentTime(videoRef.current.currentTime);
    }
  }

  function seekTo(time: number) {
    if (videoRef.current) {
      videoRef.current.currentTime = time;
      videoRef.current.play().catch(() => {
        /* el usuario puede necesitar interactuar primero; no es un error real */
      });
    }
  }

  function stepFrame(direction: 1 | -1) {
    if (!videoRef.current) return;
    const fps = video?.fps && video.fps > 0 ? video.fps : 25;
    videoRef.current.pause();
    videoRef.current.currentTime += direction * (1 / fps);
  }

  const activeCueIndex = cues.findIndex((c) => currentTime >= c.start && currentTime < c.end);

  return (
    <div className="min-h-screen bg-surface px-8 py-8">
      <header className="flex items-center gap-4 mb-6">
        <button
          onClick={() => navigate(`/project/${projectId}`)}
          className="text-slate-400 hover:text-slate-200 transition-colors"
        >
          <ArrowLeft size={20} />
        </button>
        <h1 className="text-base font-semibold text-slate-100">Vista previa</h1>
      </header>

      {error && (
        <div className="mb-4 rounded-lg border border-red-900/50 bg-red-950/30 px-4 py-2 text-sm text-red-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2">
          <div className="rounded-xl overflow-hidden bg-black">
            {projectId && (
              <video
                ref={videoRef}
                src={api.videoStreamUrl(projectId, vid)}
                controls
                onTimeUpdate={handleTimeUpdate}
                className="w-full aspect-video bg-black"
              >
                {vttUrl && <track key={vttUrl} kind="subtitles" src={vttUrl} srcLang="es" default />}
              </video>
            )}
          </div>

          <div className="mt-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <button
                onClick={() => stepFrame(-1)}
                title="Retroceder un fotograma"
                className="rounded-lg border border-surface-border p-2 text-slate-300 hover:text-slate-100"
              >
                <StepBack size={15} />
              </button>
              <button
                onClick={() => stepFrame(1)}
                title="Avanzar un fotograma"
                className="rounded-lg border border-surface-border p-2 text-slate-300 hover:text-slate-100"
              >
                <StepForward size={15} />
              </button>
              <span className="text-xs text-slate-500 ml-1">
                {formatTime(currentTime)} {video?.fps ? `· ${video.fps} fps` : ""}
              </span>
            </div>

            <div className="flex items-center gap-3">
              {(video?.translated_segment_count ?? 0) > 0 && (
                <button
                  onClick={() => setSource((s) => (s === "original" ? "translated" : "original"))}
                  className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-slate-200"
                >
                  <Languages size={13} />
                  {source === "original" ? "Ver traducción" : "Ver original"}
                </button>
              )}
              {(video?.ocr_detection_count ?? 0) > 0 && (
                <label className="flex items-center gap-1.5 text-xs text-slate-400">
                  <input type="checkbox" checked={includeOcr} onChange={(e) => setIncludeOcr(e.target.checked)} />
                  Incluir OCR
                </label>
              )}
              {loading && <span className="text-xs text-slate-500">Actualizando subtítulos...</span>}
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-surface-border bg-surface-raised p-3 max-h-[70vh] overflow-y-auto">
          <p className="text-xs font-semibold text-slate-300 mb-2 px-1">
            Líneas {cues.length > 0 && <span className="text-slate-500">({cues.length})</span>}
          </p>
          {cues.length === 0 ? (
            <p className="text-sm text-slate-500 px-1">
              Este video todavía no tiene contenido para subtitular.
            </p>
          ) : (
            <div className="flex flex-col gap-1">
              {cues.map((cue, i) => (
                <button
                  key={i}
                  onClick={() => seekTo(cue.start)}
                  className={`text-left rounded-lg px-2 py-1.5 transition-colors ${
                    i === activeCueIndex ? "bg-accent/20 border border-accent/40" : "hover:bg-surface"
                  }`}
                >
                  <p className="text-xs text-slate-500 tabular-nums">{formatTime(cue.start)}</p>
                  <p className="text-sm text-slate-200 whitespace-pre-line">{cue.text}</p>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
