"""
Modelos de entrada y salida de la API (los que aparecen en /docs).
"""

from typing import Any, Optional

from pydantic import BaseModel, Field


class Health(BaseModel):
    status: str
    version: str
    library_available: bool = Field(
        description="Hay alguna carpeta de la biblioteca disponible o zonas del host para añadirlas")
    host_browsing_available: bool = Field(description="Hay zonas del host montadas que se pueden explorar")
    max_upload_mb: float


class LibraryDirectory(BaseModel):
    name: str
    path: str


class LibraryFolder(BaseModel):
    path: str = Field(description="Ruta relativa a la raíz de la biblioteca ('' es la raíz)")
    parent: Optional[str]
    directories: list[LibraryDirectory]
    audio_files: dict[str, int] = Field(description="Archivos de audio en esta carpeta, por formato")


class HostFolder(BaseModel):
    path: str = Field(description="Ruta en el host, p. ej. /Volumes/Disco/Musica ('' es la lista de zonas)")
    parent: Optional[str] = Field(description="Ruta del host de la carpeta padre ('' son las zonas; "
                                              "null en la lista de zonas)")
    directories: list[LibraryDirectory] = Field(description="Subcarpetas, con su ruta del host")
    audio_files: dict[str, int] = Field(description="Archivos de audio en esta carpeta, por formato")


class LibraryFolderEntry(BaseModel):
    id: str = Field(description="Identificador; 'music' es el montaje fijo /music")
    name: str = Field(description="Nombre visible (último componente de la ruta)")
    host_path: Optional[str] = Field(description="Ruta en el host; null en la carpeta fija /music")
    available: bool = Field(description="Falso si la carpeta no existe ahora, p. ej. con el disco desconectado")
    fixed: bool = Field(description="Verdadero en la carpeta /music, que no se puede quitar")


class AddFolderRequest(BaseModel):
    host_path: str = Field(description="Ruta del host de la carpeta, p. ej. /Volumes/Disco/Musica")


class LibraryJobRequest(BaseModel):
    folder_id: str = Field(default="music", description="Carpeta de la biblioteca; por defecto /music")
    path: str = Field(default="", description="Subcarpeta relativa a la carpeta de la biblioteca")
    recursive: bool = True
    formats: list[str] = Field(default_factory=list, description="Vacío = todos (mp3, flac, wav)")


class Job(BaseModel):
    id: str
    source: str
    params: dict[str, Any]
    status: str
    total: int
    processed: int
    counts: dict[str, int]
    phase: Optional[str] = Field(default=None, description="Fase de una búsqueda de listas: indexing, "
                                                           "reviewing, matching o analyzing; null en el resto")
    error: Optional[str]
    created_at: str
    finished_at: Optional[str]


class JobPage(BaseModel):
    items: list[Job]
    total: int
    offset: int
    limit: int


class ResultPage(BaseModel):
    items: list[dict[str, Any]]
    total: int
    offset: int
    limit: int


# --- Listas de canciones -------------------------------------------------------

class TracklistMapping(BaseModel):
    """Qué columna es cada dato; los índices empiezan en 0 (columna A)."""

    title: int = Field(ge=0, description="Columna del título")
    artist: Optional[int] = Field(default=None, ge=0, description="Columna del artista; null si no hay")
    version: Optional[int] = Field(default=None, ge=0, description="Columna de la versión; null si no hay")
    title_has_version: bool = Field(default=False,
                                    description="El título lleva la versión entre paréntesis al final")
    header_row: Optional[int] = Field(default=None, ge=0,
                                      description="Fila de la cabecera (0 = primera); null si no hay cabecera")


class TracklistMappingChoice(TracklistMapping):
    """Asignación elegida por el usuario para una hoja concreta."""

    file_name: str
    sheet_name: Optional[str] = Field(default=None, description="Nombre de la hoja; null en los CSV")


class TrackPreview(BaseModel):
    position: int
    artist: str
    title: str
    version: str


class TracklistPreview(BaseModel):
    file_name: str
    sheet_name: Optional[str]
    name: str = Field(description="Nombre de la lista (fila de título, hoja o archivo)")
    columns: list[str] = Field(description="Nombre de cada columna, en orden")
    mapping: Optional[TracklistMapping] = Field(description="Asignación usada; null si no se ha detectado")
    raw_rows: list[list[str]] = Field(description="Primeras filas de la hoja tal cual, para asignar a mano")
    sample: list[TrackPreview] = Field(description="Primeras canciones con la asignación actual")
    track_count: int
    ignored_rows: int = Field(description="Filas sin título que no son canciones")
    warning: Optional[str]
    kind: str = Field(description="table (XLSX, CSV) o playlist (NML, M3U), que no tiene columnas")


class PlaylistSelection(BaseModel):
    """Una playlist elegida para revisarla."""

    file_name: str
    sheet_name: Optional[str] = Field(default=None, description="Playlist dentro del .nml; null en los M3U")


class CopyInfo(BaseModel):
    """Un archivo de la biblioteca y su último análisis (si lo tiene)."""

    host_path: str = Field(description="Ruta en el Mac")
    file_name: str
    format: str
    analyzed: bool
    classification: Optional[str] = None
    reason: Optional[str] = None
    bitrate: Optional[int] = None
    cutoff_frequency: Optional[float] = None
    duration: Optional[float] = None


class TrackCandidate(CopyInfo):
    score: float = Field(description="Puntuación de la coincidencia (0–100)")
    accepted: bool = Field(description="Se considera una copia de la canción")
    chosen: bool = Field(description="Es la copia elegida")
    source: bool = Field(description="Es el archivo que ya usaba la playlist")


class Track(BaseModel):
    list_idx: int
    position: int
    artist: str
    title: str
    version: str
    extra: dict[str, str] = Field(description="Columnas de la lista que no son artista, título ni versión")
    state: str = Field(description="optimal, low_quality, not_found o pending")
    reason: str
    confidence: Optional[str] = Field(description="sure, review o null si no hay candidatos")
    review: bool = Field(description="Dudosa y sin revisar")
    manual_choice: Optional[str] = Field(description="Ruta elegida a mano, 'none' (ninguna) o null")
    chosen: Optional[CopyInfo]
    source_path: Optional[str] = Field(description="Archivo que indica la playlist; null en XLSX y CSV")
    located_path: Optional[str] = Field(description="Dónde se ha encontrado ese archivo; null si falta")
    outcome: Optional[str] = Field(description="En las playlists: keep (se conserva), replace (hay una copia "
                                               "mejor), review (la hay, pero es dudosa), no_better "
                                               "(no la hay) o missing (falta el archivo)")


class TrackDetail(Track):
    candidates: list[TrackCandidate]


class TrackPage(BaseModel):
    items: list[Track]
    total: int
    offset: int
    limit: int


class TracklistSummary(BaseModel):
    list_idx: int
    name: str
    file_name: str
    sheet_name: Optional[str]
    ignored_rows: int
    kind: str = Field(description="table o playlist")
    counts: dict[str, int] = Field(description="Canciones por estado y dudosas sin revisar")
    outcomes: dict[str, int] = Field(description="Canciones por resultado de la revisión; vacío en las tablas")
    exported: int = Field(description="Canciones que lleva la playlist descargada")
    replaced: int = Field(description="De esas, cuántas usan otro archivo que la playlist original")


class TrackChoice(BaseModel):
    """Exactamente uno de los tres campos."""

    host_path: Optional[str] = Field(default=None, description="Elegir este candidato")
    none: bool = Field(default=False, description="Ningún candidato es la canción")
    auto: bool = Field(default=False, description="Volver a la elección automática")
