// Llamadas a la API de Fake Music Hunter.

import type {
  AnalysisResult, Health, HostFolder, Job, LibraryFolder, LibraryFolderEntry, LibraryJobParams, Page,
  PlaylistSelection, ResultFilters, Track, TrackChoice, TrackDetail, TrackFilters, TracklistMappingChoice, TracklistPreview,
  TracklistSummary,
} from "./types";
import type { PickedFile } from "../folderFiles";

/** Error de la API con el mensaje que devuelve el servidor (campo "detail"). */
export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

// Sin límite, una petición a un servidor que no contesta puede quedarse
// colgada minutos, y mientras tanto no se reintenta ni se avisa al usuario.
const DEFAULT_TIMEOUT_MS = 15_000;
const HEALTH_TIMEOUT_MS = 5_000;

async function request<T>(path: string, init?: RequestInit, timeoutMs = DEFAULT_TIMEOUT_MS): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, { ...init, signal: AbortSignal.timeout(timeoutMs) });
  } catch {
    throw new ApiError(0, "No se puede conectar con el servidor");
  }
  if (!response.ok) {
    throw new ApiError(response.status, await readErrorMessage(response));
  }
  return response.json() as Promise<T>;
}

async function readErrorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body.detail === "string") return body.detail;
  } catch {
    // La respuesta no era JSON; usamos el mensaje genérico
  }
  return `Error del servidor (${response.status})`;
}

type QueryValue = string | number | undefined | (string | number)[];

/** Añade los parámetros a la ruta. Las listas se envían repitiendo el parámetro. */
function withQuery(path: string, params: Record<string, QueryValue>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    const values = Array.isArray(value) ? value : [value];
    for (const item of values) {
      if (item !== undefined && item !== "") query.append(key, String(item));
    }
  }
  const text = query.toString();
  return text ? `${path}?${text}` : path;
}

export const api = {
  health: () => request<Health>("/api/health", undefined, HEALTH_TIMEOUT_MS),

  library: (folderId: string, path: string) =>
    request<LibraryFolder>(withQuery("/api/library", { folder_id: folderId, path })),

  /** Explora las zonas del host. Sin ruta, devuelve las zonas de partida. */
  host: (hostPath = "") => request<HostFolder>(withQuery("/api/host", { path: hostPath })),

  libraryFolders: () => request<LibraryFolderEntry[]>("/api/library/folders"),

  addLibraryFolder: (hostPath: string) =>
    request<LibraryFolderEntry>("/api/library/folders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ host_path: hostPath }),
    }),

  removeLibraryFolder: async (id: string) => {
    // 204 sin cuerpo: no se puede usar request(), que lee JSON
    let response: Response;
    try {
      response = await fetch(`/api/library/folders/${encodeURIComponent(id)}`,
        { method: "DELETE", signal: AbortSignal.timeout(DEFAULT_TIMEOUT_MS) });
    } catch {
      throw new ApiError(0, "No se puede conectar con el servidor");
    }
    if (!response.ok) throw new ApiError(response.status, await readErrorMessage(response));
  },

  createLibraryJob: (params: LibraryJobParams) =>
    request<Job>("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    }),

  jobs: (offset = 0, limit = 50) => request<Page<Job>>(withQuery("/api/jobs", { offset, limit })),

  job: (id: string) => request<Job>(`/api/jobs/${id}`),

  results: (id: string, filters: ResultFilters) =>
    request<Page<AnalysisResult>>(withQuery(`/api/jobs/${id}/results`, { ...filters })),

  cancelJob: (id: string) => request<Job>(`/api/jobs/${id}/cancel`, { method: "POST" }),

  eventsUrl: (id: string) => `/api/jobs/${id}/events`,

  reportUrl: (id: string, format: "csv" | "json") => `/api/jobs/${id}/report.${format}`,

  // --- Listas de canciones ---

  /** Lee las listas y devuelve su vista previa; con asignaciones, las aplica. */
  previewTracklists: (files: File[], mappings: TracklistMappingChoice[] = []) =>
    request<TracklistPreview[]>("/api/tracklists/preview",
      { method: "POST", body: tracklistForm(files, mappings) }),

  createTracklistJob: (files: File[], mappings: TracklistMappingChoice[], playlists: PlaylistSelection[],
    folderIds: string[]) => {
    const form = tracklistForm(files, mappings);
    form.append("playlists", JSON.stringify(playlists));
    folderIds.forEach((id) => form.append("folder_ids", id));
    return request<Job>("/api/tracklist-jobs", { method: "POST", body: form });
  },

  rerunTracklistJob: (id: string) => request<Job>(`/api/tracklist-jobs/${id}/rerun`, { method: "POST" }),

  tracklists: (id: string) => request<TracklistSummary[]>(`/api/tracklist-jobs/${id}/lists`),

  tracks: (id: string, filters: TrackFilters) =>
    request<Page<Track>>(withQuery(`/api/tracklist-jobs/${id}/tracks`, {
      ...filters, review: filters.review === undefined ? undefined : String(filters.review),
    })),

  track: (id: string, listIdx: number, position: number) =>
    request<TrackDetail>(`/api/tracklist-jobs/${id}/tracks/${listIdx}/${position}`),

  chooseTrackCopy: (id: string, listIdx: number, position: number, choice: TrackChoice) =>
    request<TrackDetail>(`/api/tracklist-jobs/${id}/tracks/${listIdx}/${position}/choice`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(choice),
    }),

  playlistUrl: (id: string, listIdx: number, format: "nml" | "m3u8") =>
    `/api/tracklist-jobs/${id}/playlists/${listIdx}.${format}`,

  playlistsZipUrl: (id: string, format: "nml" | "m3u8") =>
    withQuery(`/api/tracklist-jobs/${id}/playlists.zip`, { format }),

  tracklistReportUrl: (id: string, format: "csv" | "xlsx") => `/api/tracklist-jobs/${id}/report.${format}`,
};

function tracklistForm(files: File[], mappings: TracklistMappingChoice[]): FormData {
  const form = new FormData();
  files.forEach((file) => form.append("files", file, file.name));
  if (mappings.length > 0) form.append("mappings", JSON.stringify(mappings));
  return form;
}

/**
 * Sube archivos y crea un trabajo con ellos.
 *
 * Usa XMLHttpRequest en lugar de fetch porque fetch no informa del
 * progreso de la subida.
 */
export function uploadFiles(files: PickedFile[], onProgress: (fraction: number) => void): Promise<Job> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    // Como nombre va la ruta relativa, para que los resultados conserven las carpetas
    files.forEach(({ file, path }) => form.append("files", file, path));

    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/jobs/upload");
    xhr.responseType = "json";

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(xhr.response as Job);
      } else {
        const detail = xhr.response?.detail;
        reject(new ApiError(xhr.status, typeof detail === "string" ? detail : `Error del servidor (${xhr.status})`));
      }
    };
    xhr.onerror = () => reject(new ApiError(0, "No se puede conectar con el servidor"));

    xhr.send(form);
  });
}
