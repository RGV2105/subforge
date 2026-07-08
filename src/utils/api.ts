/**
 * Cliente de API hacia el backend local de SubForge.
 *
 * Centraliza la URL base y el manejo de errores para que el resto del
 * frontend no repita `fetch(...)` con detalles de transporte por todos
 * lados.
 */
const BACKEND_PORT = 8756;
export const API_BASE = `http://127.0.0.1:${BACKEND_PORT}`;
export const WS_BASE = `ws://127.0.0.1:${BACKEND_PORT}`;

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`API error ${res.status} en ${path}: ${body}`);
  }
  return res.json() as Promise<T>;
}

export interface GpuInfo {
  device: "cuda" | "rocm" | "cpu";
  name: string | null;
  vram_total_mb: number | null;
  vram_free_mb: number | null;
  cuda_available: boolean;
  torch_installed: boolean;
}

export interface HealthResponse {
  status: string;
  gpu: GpuInfo;
  engines_registered: number;
  ffmpeg_available: boolean;
}

export interface VideoInfo {
  id: number;
  filename: string;
  original_path: string;
  duration_seconds: number | null;
  fps: number | null;
  resolution: string | null;
  codec: string | null;
  size_bytes: number | null;
  has_thumbnail: boolean;
  created_at: string | null;
  audio_extracted_path: string | null;
  audio_sample_rate: number | null;
  audio_channels: number | null;
  detected_language: string | null;
  segment_count: number;
  translation_target_language: string | null;
  translated_segment_count: number;
  ocr_detection_count: number;
}

export interface SubtitleRules {
  max_chars_per_line: number;
  max_lines: number;
  max_chars_per_second: number;
  min_duration: number;
  max_duration: number;
}

export interface SubtitleCuePreview {
  start: number;
  end: number;
  text: string;
}

export const DEFAULT_SUBTITLE_RULES: SubtitleRules = {
  max_chars_per_line: 42,
  max_lines: 2,
  max_chars_per_second: 17.0,
  min_duration: 1.0,
  max_duration: 7.0,
};

export interface BatchQueueItem {
  id: number;
  video_id: number;
  order_index: number;
  status: "pending" | "processing" | "completed" | "error";
  current_step: string | null;
  error: string | null;
}

export interface BatchQueueInfo {
  id: number;
  name: string;
  steps: string[];
  config: Record<string, unknown>;
  status: "pending" | "running" | "paused" | "completed" | "cancelled";
  items: BatchQueueItem[];
}

export interface EncoderInfo {
  id: string;
  label: string;
  hardware: boolean;
}

export interface ExportInfo {
  filename: string;
  size_bytes: number;
  created_at: string;
}

export interface OcrDetection {
  id: number;
  order_index: number;
  start_time: number;
  end_time: number;
  text: string;
  text_translated: string | null;
  confidence: number | null;
  frame_filename: string | null;
  included: boolean;
}

export interface SegmentInfo {
  id: number;
  order_index: number;
  start_time: number;
  end_time: number;
  text_original: string;
  text_translated: string | null;
  is_manually_edited?: boolean;
}

export interface SpellcheckIssue {
  segment_id: number;
  word: string;
  suggestions: string[];
}

export interface SegmentUpdatePayload {
  id: number | null;
  start_time: number;
  end_time: number;
  text_original: string;
  text_translated?: string | null;
}

export interface EngineResources {
  disk_mb: number;
  ram_mb: number;
  vram_mb: number | null;
  relative_speed: string;
  relative_accuracy: string;
}

export interface JobStatus {
  id: string;
  kind: string;
  status: string;
  progress: number;
  message: string;
  result: unknown;
  error: string | null;
}

export interface EngineInfo {
  engine_id: string;
  display_name: string;
  category: string;
  description: string;
  status: "not_downloaded" | "downloading" | "ready" | "loaded" | "error";
  resources: EngineResources | null;
  actual_disk_bytes: number | null;
}

export interface BenchmarkResult {
  elapsed_seconds: number;
  detail: string;
}

export interface ProjectManifest {
  project_id: string;
  name: string;
  app_version: string;
  created_at: string;
  updated_at: string;
  source_language: string | null;
  target_languages: string[];
}

export const api = {
  health: () => request<HealthResponse>("/api/health"),
  listEngines: (category?: string) =>
    request<{ engines: EngineInfo[] }>(`/api/engines${category ? `?category=${category}` : ""}`),
  gpuStatus: () => request<GpuInfo>("/api/engines/gpu"),
  downloadEngine: (engineId: string) =>
    request<{ job_id: string }>(`/api/engines/${engineId}/download`, { method: "POST" }),
  deleteEngine: (engineId: string) =>
    request<{ deleted: boolean }>(`/api/engines/${engineId}`, { method: "DELETE" }),
  benchmarkEngine: (engineId: string) =>
    request<{ job_id: string }>(`/api/engines/${engineId}/benchmark`, { method: "POST" }),
  getJobStatus: (jobId: string) => request<JobStatus>(`/api/jobs/${jobId}`),

  listProjects: () => request<{ projects: ProjectManifest[] }>("/api/projects"),
  createProject: (name: string) =>
    request<ProjectManifest>("/api/projects", { method: "POST", body: JSON.stringify({ name }) }),
  getProject: (projectId: string) => request<ProjectManifest>(`/api/projects/${projectId}`),
  deleteProject: (projectId: string) =>
    request<{ deleted: boolean }>(`/api/projects/${projectId}`, { method: "DELETE" }),
  createBackup: (projectId: string) =>
    request<{ backup_file: string }>(`/api/projects/${projectId}/backup`, { method: "POST" }),

  listVideos: (projectId: string) =>
    request<{ videos: VideoInfo[] }>(`/api/projects/${projectId}/videos`),
  importVideo: (projectId: string, path: string) =>
    request<VideoInfo>(`/api/projects/${projectId}/videos`, {
      method: "POST",
      body: JSON.stringify({ path }),
    }),
  deleteVideo: (projectId: string, videoId: number) =>
    request<{ deleted: boolean }>(`/api/projects/${projectId}/videos/${videoId}`, { method: "DELETE" }),
  thumbnailUrl: (projectId: string, videoId: number) =>
    `${API_BASE}/api/projects/${projectId}/videos/${videoId}/thumbnail`,
  videoStreamUrl: (projectId: string, videoId: number) =>
    `${API_BASE}/api/projects/${projectId}/videos/${videoId}/stream`,
  extractAudio: (projectId: string, videoId: number, sampleRate: number, channels: number) =>
    request<{ job_id: string }>(`/api/projects/${projectId}/videos/${videoId}/audio`, {
      method: "POST",
      body: JSON.stringify({ sample_rate: sampleRate, channels }),
    }),

  runTranscription: (
    projectId: string,
    videoId: number,
    modelSize: string,
    language: string | null,
    chunkMinutes = 10.0,
    cpuThreads = 0
  ) =>
    request<{ job_id: string }>(`/api/projects/${projectId}/videos/${videoId}/transcription`, {
      method: "POST",
      body: JSON.stringify({
        model_size: modelSize, language,
        chunk_minutes: chunkMinutes, cpu_threads: cpuThreads,
      }),
    }),
  getTranscription: (projectId: string, videoId: number) =>
    request<{ segments: SegmentInfo[] }>(`/api/projects/${projectId}/videos/${videoId}/transcription`),
  saveSegments: (projectId: string, videoId: number, segments: SegmentUpdatePayload[]) =>
    request<{ segment_count: number }>(`/api/projects/${projectId}/videos/${videoId}/transcription`, {
      method: "PUT",
      body: JSON.stringify({ segments }),
    }),
  replaceInSegments: (projectId: string, videoId: number, find: string, replace: string, caseSensitive: boolean) =>
    request<{ replacements: number; segments: SegmentInfo[] }>(
      `/api/projects/${projectId}/videos/${videoId}/transcription/replace`,
      { method: "POST", body: JSON.stringify({ find, replace, case_sensitive: caseSensitive }) }
    ),
  spellcheck: (projectId: string, videoId: number, language: string) =>
    request<{ issues: SpellcheckIssue[] }>(
      `/api/projects/${projectId}/videos/${videoId}/transcription/spellcheck?language=${language}`
    ),

  runTranslation: (
    projectId: string,
    videoId: number,
    engineId: string,
    sourceLanguage: string,
    targetLanguage: string,
    onlyDirty = true
  ) =>
    request<{ job_id: string }>(`/api/projects/${projectId}/videos/${videoId}/translation`, {
      method: "POST",
      body: JSON.stringify({
        engine_id: engineId,
        source_language: sourceLanguage,
        target_language: targetLanguage,
        only_dirty: onlyDirty,
      }),
    }),

  runOcr: (
    projectId: string,
    videoId: number,
    engineId: string,
    languages: string[],
    intervalSeconds: number,
    translateTo?: string | null,
    translationEngineId = "nllb-200-distilled-600m"
  ) =>
    request<{ job_id: string }>(`/api/projects/${projectId}/videos/${videoId}/ocr`, {
      method: "POST",
      body: JSON.stringify({
        engine_id: engineId, languages, interval_seconds: intervalSeconds,
        translate_to: translateTo || null,
        translation_engine_id: translationEngineId,
      }),
    }),
  listOcrDetections: (projectId: string, videoId: number) =>
    request<{ detections: OcrDetection[] }>(`/api/projects/${projectId}/videos/${videoId}/ocr`),
  updateOcrDetection: (projectId: string, videoId: number, detectionId: number, changes: { text?: string; included?: boolean }) =>
    request<OcrDetection>(`/api/projects/${projectId}/videos/${videoId}/ocr/${detectionId}`, {
      method: "PATCH",
      body: JSON.stringify(changes),
    }),
  deleteOcrDetection: (projectId: string, videoId: number, detectionId: number) =>
    request<{ deleted: boolean }>(`/api/projects/${projectId}/videos/${videoId}/ocr/${detectionId}`, {
      method: "DELETE",
    }),
  ocrFrameUrl: (projectId: string, videoId: number, detectionId: number) =>
    `${API_BASE}/api/projects/${projectId}/videos/${videoId}/ocr/${detectionId}/frame`,
  translateOcr: (projectId: string, videoId: number, engineId: string, sourceLanguage: string, targetLanguage: string) =>
    request<{ job_id: string }>(`/api/projects/${projectId}/videos/${videoId}/ocr/translate`, {
      method: "POST",
      body: JSON.stringify({ engine_id: engineId, source_language: sourceLanguage, target_language: targetLanguage }),
    }),

  previewSubtitles: (
    projectId: string,
    videoId: number,
    source: "original" | "translated",
    includeOcr: boolean,
    rules: SubtitleRules
  ) =>
    request<{ cue_count: number; cues: SubtitleCuePreview[] }>(
      `/api/projects/${projectId}/videos/${videoId}/subtitles/preview`,
      { method: "POST", body: JSON.stringify({ source, include_ocr: includeOcr, rules }) }
    ),
  exportSubtitles: (
    projectId: string,
    videoId: number,
    format: string,
    source: "original" | "translated",
    includeOcr: boolean,
    rules: SubtitleRules
  ) =>
    request<{ filename: string }>(`/api/projects/${projectId}/videos/${videoId}/subtitles/export`, {
      method: "POST",
      body: JSON.stringify({ format, source, include_ocr: includeOcr, rules }),
    }),
  subtitleDownloadUrl: (projectId: string, videoId: number, filename: string) =>
    `${API_BASE}/api/projects/${projectId}/videos/${videoId}/subtitles/download/${filename}`,

  listEncoders: (projectId: string, videoId: number) =>
    request<{ encoders: EncoderInfo[] }>(`/api/projects/${projectId}/videos/${videoId}/export/encoders`),
  exportVideo: (
    projectId: string,
    videoId: number,
    encoder: string,
    quality: string,
    resolution: string | null,
    source: "original" | "translated",
    includeOcr: boolean,
    rules: SubtitleRules
  ) =>
    request<{ job_id: string }>(`/api/projects/${projectId}/videos/${videoId}/export`, {
      method: "POST",
      body: JSON.stringify({
        encoder, quality, resolution,
        source, include_ocr: includeOcr, rules,
      }),
    }),
  listExports: (projectId: string) =>
    request<{ exports: ExportInfo[] }>(`/api/projects/${projectId}/exports`),
  exportDownloadUrl: (projectId: string, filename: string) =>
    `${API_BASE}/api/projects/${projectId}/exports/${filename}/download`,
  deleteExport: (projectId: string, filename: string) =>
    request<{ deleted: boolean }>(`/api/projects/${projectId}/exports/${filename}`, { method: "DELETE" }),

  createBatchQueue: (projectId: string, name: string, videoIds: number[], steps: string[], config: Record<string, unknown>) =>
    request<BatchQueueInfo>(`/api/projects/${projectId}/batch`, {
      method: "POST",
      body: JSON.stringify({ name, video_ids: videoIds, steps, config }),
    }),
  listBatchQueues: (projectId: string) =>
    request<{ queues: BatchQueueInfo[] }>(`/api/projects/${projectId}/batch`),
  getBatchQueue: (projectId: string, queueId: number) =>
    request<BatchQueueInfo>(`/api/projects/${projectId}/batch/${queueId}`),
  startBatchQueue: (projectId: string, queueId: number) =>
    request<{ started: boolean }>(`/api/projects/${projectId}/batch/${queueId}/start`, { method: "POST" }),
  pauseBatchQueue: (projectId: string, queueId: number) =>
    request<{ paused: boolean }>(`/api/projects/${projectId}/batch/${queueId}/pause`, { method: "POST" }),
  resumeBatchQueue: (projectId: string, queueId: number) =>
    request<{ resumed: boolean }>(`/api/projects/${projectId}/batch/${queueId}/resume`, { method: "POST" }),
  cancelBatchQueue: (projectId: string, queueId: number) =>
    request<{ cancelled: boolean }>(`/api/projects/${projectId}/batch/${queueId}/cancel`, { method: "POST" }),
  deleteBatchQueue: (projectId: string, queueId: number) =>
    request<{ deleted: boolean }>(`/api/projects/${projectId}/batch/${queueId}`, { method: "DELETE" }),
};

/** Abre un WebSocket de progreso para un job y despacha callbacks por evento. */
export function subscribeToJob(
  jobId: string,
  onUpdate: (data: { status: string; progress: number; message: string; error: string | null }) => void
): () => void {
  const ws = new WebSocket(`${WS_BASE}/ws/jobs/${jobId}`);
  ws.onmessage = (event) => onUpdate(JSON.parse(event.data));
  return () => ws.close();
}
