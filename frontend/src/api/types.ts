// Tipos de la API. Deben coincidir con los modelos de src/web/schemas.py
// y con AnalysisResult de src/core/result.py.

export type Classification = "legitimate" | "fake" | "suspicious" | "error";

export const CLASSIFICATIONS: Classification[] = ["legitimate", "fake", "suspicious", "error"];

/** Clasificaciones que cuentan como "problema" en el filtro "Solo problemas". */
export const PROBLEM_CLASSIFICATIONS: Classification[] = ["fake", "suspicious", "error"];

export type JobStatus = "queued" | "running" | "completed" | "failed" | "cancelled";

export const ACTIVE_STATUSES: JobStatus[] = ["queued", "running"];

export interface Health {
  status: string;
  version: string;
  /** Hay alguna carpeta de la biblioteca disponible o zonas del host para añadirlas. */
  library_available: boolean;
  /** Hay zonas del host (discos, carpeta de usuario) montadas para explorar. */
  host_browsing_available: boolean;
  max_upload_mb: number;
}

export interface LibraryFolder {
  path: string;
  parent: string | null;
  directories: { name: string; path: string }[];
  audio_files: Record<string, number>;
}

/**
 * Carpeta del host al explorar. Las rutas son las del Mac ("/Volumes/Disco");
 * path "" es la lista de zonas de partida, y su parent es null.
 */
export type HostFolder = LibraryFolder;

/** Carpeta de la biblioteca: la fija /music o una añadida desde la web. */
export interface LibraryFolderEntry {
  id: string;
  name: string;
  /** Ruta del host; null en la carpeta fija /music. */
  host_path: string | null;
  available: boolean;
  fixed: boolean;
}

export interface LibraryJobParams {
  /** Carpeta de la biblioteca; sin ella, /music. */
  folder_id?: string;
  path: string;
  recursive: boolean;
  formats: string[];
  /** Ruta del host analizada; solo en trabajos sobre carpetas añadidas. */
  host_path?: string;
}

export interface UploadJobParams {
  files: string[];
}

export interface TracklistJobParams {
  /** Nombre de cada lista de la búsqueda. */
  lists: string[];
  folders: { folder_id: string; host_path: string }[];
}

export interface Job {
  id: string;
  source: "library" | "upload" | "tracklist";
  params: Partial<LibraryJobParams & UploadJobParams & TracklistJobParams>;
  status: JobStatus;
  total: number;
  processed: number;
  /**
   * En los análisis, archivos por clasificación. En las búsquedas de listas,
   * canciones por estado (TrackState) y "review" (dudosas sin revisar).
   */
  counts: Record<string, number>;
  /** Fase de una búsqueda de listas; null en los análisis. */
  phase?: SearchPhase | null;
  error: string | null;
  created_at: string;
  finished_at: string | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}

export interface AnalysisResult {
  file_name: string;
  file_path: string;
  format: string;
  classification: Classification;
  reason: string;
  bitrate: number | null;
  sample_rate: number | null;
  channels: number | null;
  duration: number | null;
  file_size: number | null;
  cutoff_frequency: number | null;
  spectral_presence: number | null;
  high_freq_energy: number | null;
  has_content_above_20k: boolean | null;
  dynamic_range: number | null;
}

/** Claves de orden que admite la API; "severity" = fake, sospechoso, error, legítimo. */
export type ResultSortKey =
  "severity" | "file_name" | "format" | "bitrate" | "cutoff_frequency" | "spectral_presence";

export type SortOrder = "asc" | "desc";

export interface ResultFilters {
  classification: Classification[];
  format?: string;
  q?: string;
  sort?: ResultSortKey;
  order?: SortOrder;
  offset?: number;
  limit?: number;
}

// --- Listas de canciones (src/web/schemas.py) ----------------------------------

export type SearchPhase = "indexing" | "reviewing" | "matching" | "analyzing";

export type TrackState = "optimal" | "low_quality" | "not_found" | "pending";

export const TRACK_STATES: TrackState[] = ["optimal", "low_quality", "not_found", "pending"];

/** Resultado de revisar una canción de una playlist (NML, M3U). */
export type TrackOutcome = "keep" | "replace" | "review" | "no_better" | "missing";

export const TRACK_OUTCOMES: TrackOutcome[] = ["keep", "replace", "review", "no_better", "missing"];

/** Una tabla (XLSX, CSV) tiene columnas; una playlist (NML, M3U) ya apunta a archivos. */
export type TracklistKind = "table" | "playlist";

export interface PlaylistSelection {
  file_name: string;
  sheet_name: string | null;
}

/** Qué columna es cada dato; los índices empiezan en 0 (columna A). */
export interface TracklistMapping {
  title: number;
  artist: number | null;
  version: number | null;
  title_has_version: boolean;
  /** Fila de la cabecera (0 = primera); null si la hoja no tiene cabecera. */
  header_row: number | null;
}

/** Asignación elegida para una hoja concreta, tal como la recibe la API. */
export interface TracklistMappingChoice extends TracklistMapping {
  file_name: string;
  sheet_name: string | null;
}

export interface TracklistPreview {
  file_name: string;
  /** Nombre de la hoja; null en los CSV. */
  sheet_name: string | null;
  name: string;
  columns: string[];
  mapping: TracklistMapping | null;
  raw_rows: string[][];
  sample: { position: number; artist: string; title: string; version: string }[];
  track_count: number;
  ignored_rows: number;
  warning: string | null;
  kind: TracklistKind;
}

export interface CopyInfo {
  /** Ruta en el Mac. */
  host_path: string;
  file_name: string;
  format: string;
  analyzed: boolean;
  classification: Classification | null;
  reason: string | null;
  bitrate: number | null;
  cutoff_frequency: number | null;
  duration: number | null;
}

export interface TrackCandidate extends CopyInfo {
  score: number;
  /** Se considera una copia de la canción. */
  accepted: boolean;
  chosen: boolean;
  /** Es el archivo que ya usaba la playlist. */
  source: boolean;
}

export interface Track {
  list_idx: number;
  position: number;
  artist: string;
  title: string;
  version: string;
  extra: Record<string, string>;
  state: TrackState;
  reason: string;
  confidence: "sure" | "review" | null;
  /** Dudosa y sin revisar. */
  review: boolean;
  /** Ruta elegida a mano, "none" (ninguna) o null (automática). */
  manual_choice: string | null;
  chosen: CopyInfo | null;
  /** Archivo que indica la playlist; null en XLSX y CSV. */
  source_path: string | null;
  /** Dónde se ha encontrado ese archivo; null si falta. */
  located_path: string | null;
  outcome: TrackOutcome | null;
}

export interface TrackDetail extends Track {
  candidates: TrackCandidate[];
}

export interface TracklistSummary {
  list_idx: number;
  name: string;
  file_name: string;
  sheet_name: string | null;
  ignored_rows: number;
  /** Canciones por estado y "review" (dudosas sin revisar). */
  counts: Record<TrackState | "review", number>;
  kind: TracklistKind;
  /** Canciones por resultado; vacío en las tablas. */
  outcomes: Partial<Record<TrackOutcome, number>>;
  /** Canciones que lleva la playlist descargada y cuántas cambian de archivo. */
  exported: number;
  replaced: number;
}

export interface TrackFilters {
  list?: number;
  state: TrackState[];
  review?: boolean;
  outcome?: TrackOutcome;
  offset?: number;
  limit?: number;
}

/** Elección de copia: un candidato, ninguno o la automática. */
export type TrackChoice = { host_path: string } | { none: true } | { auto: true };

