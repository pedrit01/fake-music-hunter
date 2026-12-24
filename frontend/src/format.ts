// Textos y formatos que se muestran al usuario.

import type { Classification, Job, JobStatus, SearchPhase, TrackOutcome, TrackState } from "./api/types";

export const CLASSIFICATION_LABELS: Record<Classification, string> = {
  legitimate: "Legítimo",
  fake: "Fake",
  suspicious: "Sospechoso",
  error: "Error",
};

export const STATUS_LABELS: Record<JobStatus, string> = {
  queued: "En cola",
  running: "Analizando",
  completed: "Completado",
  failed: "Fallido",
  cancelled: "Cancelado",
};

export const TRACK_STATE_LABELS: Record<TrackState, string> = {
  optimal: "Óptima",
  low_quality: "Baja calidad",
  not_found: "No encontrada",
  pending: "Pendiente",
};

export const TRACK_OUTCOME_LABELS: Record<TrackOutcome, string> = {
  keep: "Se conserva",
  replace: "Hay una copia mejor",
  review: "Posible copia mejor, por revisar",
  no_better: "No hay una copia mejor",
  missing: "Falta el archivo",
};

export const PHASE_LABELS: Record<SearchPhase, string> = {
  indexing: "Indexando las carpetas",
  reviewing: "Revisando los archivos de la playlist",
  matching: "Buscando las canciones",
  analyzing: "Analizando",
};

/** Fase de una búsqueda de listas ("En cola", "Indexando las carpetas"…) o su estado al terminar. */
export function searchPhaseText(job: Job): string {
  if (job.status === "queued") return "En cola";
  return job.phase ? PHASE_LABELS[job.phase] : STATUS_LABELS[job.status];
}

/** Fases que analizan archivos y tienen un avance que contar. */
export function isCountingPhase(job: Job): boolean {
  return job.phase === "reviewing" || job.phase === "analyzing";
}

/** Avance de una búsqueda en marcha, en una línea: para el historial y el aviso de Listas. */
export function searchProgressText(job: Job): string {
  if (isCountingPhase(job)) {
    return `${searchPhaseText(job)}: ${formatCount(job.processed)} de ${formatCount(job.total)} archivos`;
  }
  return `${searchPhaseText(job)}…`;
}

const dateFormatter = new Intl.DateTimeFormat("es-ES", { dateStyle: "medium", timeStyle: "short" });

export function formatDate(iso: string | null): string {
  return iso ? dateFormatter.format(new Date(iso)) : "—";
}

export function formatPercent(part: number, total: number): string {
  const percent = total > 0 ? (part / total) * 100 : 0;
  return `${percent.toLocaleString("es-ES", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} %`;
}

export function formatNumber(value: number | null, unit: string, decimals = 1): string {
  return value === null ? "—" : `${value.toLocaleString("es-ES", { maximumFractionDigits: decimals })} ${unit}`;
}

/** Número entero con separador de miles: 1.234 */
export function formatCount(value: number): string {
  return value.toLocaleString("es-ES");
}

export function formatBitrate(bps: number | null): string {
  return bps === null ? "—" : `${Math.round(bps / 1000)} kbps`;
}

export function formatBytes(bytes: number | null): string {
  if (bytes === null) return "—";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toLocaleString("es-ES", { maximumFractionDigits: 1 })} ${units[unit]}`;
}

/** Describe de dónde salen los archivos de un trabajo. */
export function describeSource(job: Job): string {
  if (job.source === "tracklist") {
    const lists = job.params.lists ?? [];
    return lists.length === 1 ? `Lista: ${lists[0]}` : `Listas: ${lists.join(", ")}`;
  }
  if (job.source === "upload") {
    const files = job.params.files ?? [];
    const count = `${formatCount(files.length)} ${files.length === 1 ? "archivo" : "archivos"}`;
    const folder = commonTopFolder(files);
    return folder ? `Subida de la carpeta "${folder}" (${count})` : `Subida de ${count}`;
  }
  // Las carpetas añadidas guardan la ruta del host, que se sigue viendo aunque se quiten
  if (job.params.host_path) return `Carpeta: ${job.params.host_path}`;
  const path = job.params.path ? job.params.path : "Biblioteca completa";
  return `Carpeta: ${path}`;
}

/** Duración en minutos y segundos: 5:42 */
export function formatDuration(seconds: number | null): string {
  if (seconds === null) return "—";
  const total = Math.round(seconds);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

/** Ruta de la página de un trabajo: las búsquedas de listas tienen la suya. */
export function jobPath(job: Pick<Job, "id" | "source">): string {
  return job.source === "tracklist" ? `/listas/${job.id}` : `/jobs/${job.id}`;
}

/** Carpeta de primer nivel que comparten todos los archivos subidos, si la hay. */
function commonTopFolder(files: string[]): string | null {
  const folders = new Set(files.map((file) => (file.includes("/") ? file.split("/")[0] : null)));
  if (folders.size !== 1) return null;
  return [...folders][0];
}
