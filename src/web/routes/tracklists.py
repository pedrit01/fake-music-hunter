"""
Listas de canciones: vista previa, búsqueda en la biblioteca, revisión y descargas.

Los archivos subidos se leen en memoria y no se guardan: entre la vista
previa y la búsqueda el cliente los vuelve a mandar con la asignación de
columnas que haya confirmado.
"""

import asyncio
import os
from dataclasses import asdict
from pathlib import Path, PurePosixPath
from typing import Callable, Literal, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import TypeAdapter, ValidationError

from src.tracklists.exporters import (DEFAULT_BOOT_VOLUME, PlaylistTrack, ReportRow, report_to_csv, report_to_xlsx,
                                      safe_file_name, to_m3u8, to_nml, to_zip)
from src.tracklists.ranking import MANUAL_NONE, STATES
from src.tracklists.playlists import ORIGINAL_TITLE, is_playlist, max_bytes, read_playlists
from src.tracklists.reader import (KIND_PLAYLIST, ColumnMapping, Tracklist, TracklistError, build_tracklist,
                                   read_sheets)
from src.web.dependencies import get_manager, get_settings, get_store
from src.web.jobs import JobManager
from src.web.paths import PathOutsideLibrary, host_to_container
from src.web.routes.library import MUSIC_FOLDER_ID, _folder_root
from src.web.schemas import (CopyInfo, Job, PlaylistSelection, Track, TrackCandidate, TrackChoice, TrackDetail,
                             TracklistMappingChoice, TracklistPreview, TracklistSummary, TrackPage,
                             TrackPreview)
from src.web.settings import Settings
from src.web.store import SOURCE_TRACKLIST, JobStore
from src.web.tracklist_jobs import SearchFolder, empty_search_counts, make_search_work, reevaluate_track
from src.web.tracklist_store import OUTCOMES, TracklistStore

router = APIRouter(tags=["listas"])

# Archivos de lista por petición
MAX_TRACKLIST_FILES = 20
# Filas de la hoja y canciones que se devuelven en la vista previa
PREVIEW_RAW_ROWS = 8
PREVIEW_TRACKS = 5

StateParam = Literal["optimal", "low_quality", "not_found", "pending"]
OutcomeParam = Literal["keep", "replace", "review", "no_better", "missing"]

# Para distinguir en Traktor la playlist revisada de la original
REVISED_SUFFIX = " (revisada)"

FIXED_FOLDER_DETAIL = ("La carpeta fija /music no se puede usar para buscar listas: no se conoce su ruta en "
                       "el Mac, que es la que necesita la playlist. Añade la carpeta desde el explorador "
                       "del host en la pestaña Biblioteca.")

_MAPPINGS = TypeAdapter(list[TracklistMappingChoice])
_SELECTION = TypeAdapter(list[PlaylistSelection])


def get_tracklists(store: JobStore = Depends(get_store)) -> TracklistStore:
    return TracklistStore(store)


# --- Lectura de las listas --------------------------------------------------------

async def _read_uploads(files: list[UploadFile],
                        mappings_json: Optional[str],
                        boot_volume: str) -> list[tuple[Tracklist, list[list[str]]]]:
    """Lee los archivos subidos y aplica las asignaciones elegidas.

    Devuelve cada lista con las filas de su hoja tal cual (ninguna en las playlists).

    Raises:
        HTTPException 400: archivo no válido o asignación mal formada.
    """
    if not files:
        raise HTTPException(status_code=400, detail="No se ha subido ninguna lista")
    if len(files) > MAX_TRACKLIST_FILES:
        raise HTTPException(status_code=400,
                            detail=f"Como máximo se pueden subir {MAX_TRACKLIST_FILES} listas a la vez")
    mappings = _parse_mappings(mappings_json)

    tracklists = []
    for upload in files:
        file_name = PurePosixPath((upload.filename or "lista").replace("\\", "/")).name
        # Uno más que el límite basta para saber si lo supera, sin leer más
        data = await upload.read(max_bytes(file_name) + 1)
        try:
            if is_playlist(file_name):
                # En un hilo: una colección de Traktor tarda en leerse
                playlists = await asyncio.to_thread(read_playlists, file_name, data, boot_volume)
                tracklists.extend((playlist, []) for playlist in playlists)
                continue
            sheets = read_sheets(file_name, data)
        except TracklistError as error:
            raise HTTPException(status_code=400, detail=str(error))
        for sheet in sheets:
            mapping = mappings.get((file_name, sheet.sheet_name))
            if mapping is not None and not _mapping_fits(mapping, sheet.rows):
                raise HTTPException(status_code=400,
                                    detail=f"La asignación de columnas de {_sheet_label(file_name, sheet.sheet_name)} "
                                           "no corresponde a sus columnas")
            tracklists.append((build_tracklist(sheet, mapping), sheet.rows))
    return tracklists


def _parse_mappings(mappings_json: Optional[str]) -> dict[tuple[str, Optional[str]], ColumnMapping]:
    if not mappings_json:
        return {}
    try:
        choices = _MAPPINGS.validate_json(mappings_json)
    except ValidationError:
        raise HTTPException(status_code=400, detail="La asignación de columnas no es válida")
    return {(choice.file_name, choice.sheet_name): ColumnMapping(
        title=choice.title, artist=choice.artist, version=choice.version,
        title_has_version=choice.title_has_version, header_row=choice.header_row) for choice in choices}


def _parse_selection(selection_json: Optional[str]) -> Optional[set[tuple[str, Optional[str]]]]:
    """Playlists elegidas, o None si no se ha mandado ninguna selección (entran todas)."""
    if selection_json is None:
        return None
    try:
        return {(item.file_name, item.sheet_name) for item in _SELECTION.validate_json(selection_json)}
    except ValidationError:
        raise HTTPException(status_code=400, detail="La selección de playlists no es válida")


def _mapping_fits(mapping: ColumnMapping, rows: list[list[str]]) -> bool:
    width = max((len(row) for row in rows), default=0)
    columns = [mapping.title, mapping.artist, mapping.version]
    return (all(column is None or column < width for column in columns)
            and (mapping.header_row is None or mapping.header_row < len(rows)))


def _sheet_label(file_name: str, sheet_name: Optional[str]) -> str:
    return f"{file_name} (hoja {sheet_name})" if sheet_name else file_name


def _preview(tracklist: Tracklist, rows: list[list[str]]) -> TracklistPreview:
    return TracklistPreview(
        file_name=tracklist.file_name, sheet_name=tracklist.sheet_name, name=tracklist.name,
        columns=tracklist.columns, mapping=asdict(tracklist.mapping) if tracklist.mapping else None,
        raw_rows=rows[:PREVIEW_RAW_ROWS],
        sample=[TrackPreview(position=t.position, artist=t.artist, title=t.title, version=t.version)
                for t in tracklist.tracks[:PREVIEW_TRACKS]],
        track_count=len(tracklist.tracks), ignored_rows=tracklist.ignored_rows, warning=tracklist.warning,
        kind=tracklist.kind)


@router.post("/tracklists/preview", response_model=list[TracklistPreview],
             summary="Vista previa de listas de canciones",
             description="Lee uno o varios .xlsx, .csv, .nml, .m3u o .m3u8 y devuelve, por hoja o playlist, la asignación de columnas "
                         "detectada, las primeras filas y las primeras canciones. Con `mappings` (JSON) se "
                         "vuelven a leer con la asignación elegida. No guarda nada.")
async def preview_tracklists(
    files: list[UploadFile] = File(description="Archivos .xlsx, .csv, .nml, .m3u o .m3u8"),
    mappings: Optional[str] = Form(None, description="JSON: lista de asignaciones por archivo y hoja"),
    settings: Settings = Depends(get_settings),
) -> list[TracklistPreview]:
    read = await _read_uploads(files, mappings, boot_volume_name(settings.host_root))
    return [_preview(tracklist, rows) for tracklist, rows in read]


# --- Búsqueda --------------------------------------------------------------------

def _search_folders(settings: Settings, store: JobStore, folder_ids: list[str]) -> list[SearchFolder]:
    if not folder_ids:
        raise HTTPException(status_code=400, detail="Elige al menos una carpeta de la biblioteca")
    folders = []
    for folder_id in dict.fromkeys(folder_ids):
        if folder_id == MUSIC_FOLDER_ID:
            raise HTTPException(status_code=400, detail=FIXED_FOLDER_DETAIL)
        container_path, host_path = _folder_root(settings, store, folder_id)
        folders.append(SearchFolder(folder_id=folder_id, host_path=host_path, container_path=container_path))
    return folders


def _file_finder(settings: Settings) -> Callable[[str], Optional[Path]]:
    """Localiza archivos del Mac fuera de las carpetas elegidas.

    La ruta viene de un archivo subido: solo se aceptan las que caen dentro de
    las zonas montadas del host.
    """
    def find(host_path: str) -> Optional[Path]:
        try:
            path = host_to_container(settings.host_root, host_path)
            return path if path.is_file() else None
        except (PathOutsideLibrary, OSError, ValueError):
            return None
    return find


def _start_search(settings: Settings, store: JobStore, tracklists: TracklistStore, manager: JobManager,
                  folders: list[SearchFolder], lists: list[dict]) -> dict:
    """Crea el trabajo, guarda las listas y lanza la búsqueda.

    Cada elemento de `lists` lleva name, file_name, sheet_name, mapping,
    ignored_rows, kind y tracks (con su elección manual si viene de repetir).
    """
    params = {"lists": [item["name"] for item in lists],
              "folders": [{"folder_id": f.folder_id, "host_path": f.host_path} for f in folders]}
    job = store.create_job(SOURCE_TRACKLIST, params, counts=empty_search_counts())
    for list_idx, item in enumerate(lists):
        tracklists.save_tracklist(job["id"], list_idx, item["name"], item["file_name"], item["sheet_name"],
                                  item["mapping"], item["ignored_rows"], item["tracks"], item["kind"])
    store.update_progress(job["id"], 0, tracklists.state_counts(job["id"]))
    manager.start_work(job["id"], make_search_work(tracklists, folders,
                                                      find_file=_file_finder(settings)))
    return store.get_job(job["id"])


# Las rutas que lanzan trabajos son async (ver CLAUDE.md)
@router.post("/tracklist-jobs", response_model=Job, status_code=201, summary="Buscar listas en la biblioteca",
             description="Lee las listas con la asignación confirmada y busca sus canciones en las carpetas "
                         "elegidas (las añadidas desde el host; no la fija /music). Responde 400 si una lista "
                         "no es válida o se elige /music, y 404 si una carpeta no existe o no está disponible.")
async def create_tracklist_job(
    files: list[UploadFile] = File(description="Archivos .xlsx, .csv, .nml, .m3u o .m3u8"),
    folder_ids: list[str] = Form(description="Carpetas de la biblioteca donde buscar"),
    mappings: Optional[str] = Form(None, description="JSON: lista de asignaciones por archivo y hoja"),
    playlists: Optional[str] = Form(None, description="JSON: playlists elegidas (file_name y sheet_name). Sin este "
                                                      "campo entran todas; no afecta a los XLSX y CSV"),
    settings: Settings = Depends(get_settings),
    store: JobStore = Depends(get_store),
    tracklists: TracklistStore = Depends(get_tracklists),
    manager: JobManager = Depends(get_manager),
) -> dict:
    folders = _search_folders(settings, store, folder_ids)
    selected = _parse_selection(playlists)
    uploads = await _read_uploads(files, mappings, boot_volume_name(settings.host_root))
    read = [t for t, _ in uploads if t.tracks and (
        t.kind != KIND_PLAYLIST or selected is None or (t.file_name, t.sheet_name) in selected)]
    if not read:
        if selected is not None and any(t.kind == KIND_PLAYLIST for t, _ in uploads):
            raise HTTPException(status_code=400, detail="Elige al menos una playlist para revisar")
        raise HTTPException(status_code=400, detail="Ninguna lista tiene canciones con la asignación elegida")
    lists = [{"name": t.name, "file_name": t.file_name, "sheet_name": t.sheet_name,
              "mapping": asdict(t.mapping) if t.mapping else {}, "ignored_rows": t.ignored_rows, "kind": t.kind,
              "tracks": [asdict(track) for track in t.tracks]} for t in read]
    return _start_search(settings, store, tracklists, manager, folders, lists)


@router.post("/tracklist-jobs/{job_id}/rerun", response_model=Job, status_code=201,
             summary="Repetir una búsqueda",
             description="Crea una búsqueda nueva con las mismas listas y carpetas, conservando las elecciones "
                         "manuales. Los archivos que no han cambiado no se vuelven a analizar.")
async def rerun_tracklist_job(
    job_id: str,
    settings: Settings = Depends(get_settings),
    store: JobStore = Depends(get_store),
    tracklists: TracklistStore = Depends(get_tracklists),
    manager: JobManager = Depends(get_manager),
) -> dict:
    job = _search_or_404(store, job_id)
    folders = _search_folders(settings, store, [folder["folder_id"] for folder in job["params"]["folders"]])
    tracks, _ = tracklists.list_tracks(job_id)
    lists = []
    for item in tracklists.list_tracklists(job_id):
        item_tracks = [{"position": t["position"], "artist": t["artist"], "title": t["title"],
                        "version": t["version"], "extra": t["extra"], "manual_choice": t["manual_choice"],
                        "source_path": t["source_path"]}
                       for t in tracks if t["list_idx"] == item["list_idx"]]
        lists.append(dict(item, tracks=item_tracks))
    return _start_search(settings, store, tracklists, manager, folders, lists)


# --- Consulta y revisión ------------------------------------------------------------

def _search_or_404(store: JobStore, job_id: str) -> dict:
    job = store.get_job(job_id)
    if job is None or job["source"] != SOURCE_TRACKLIST:
        raise HTTPException(status_code=404, detail="Búsqueda no encontrada")
    return job


def _copy_info(host_path: str, analysis: Optional[dict]) -> dict:
    analysis = analysis or {}
    return {"host_path": host_path, "file_name": PurePosixPath(host_path).name,
            "format": analysis.get("format") or PurePosixPath(host_path).suffix.lower(),
            "analyzed": bool(analysis), "classification": analysis.get("classification"),
            "reason": analysis.get("reason"), "bitrate": analysis.get("bitrate"),
            "cutoff_frequency": analysis.get("cutoff_frequency"), "duration": analysis.get("duration")}


def _track_out(track: dict, analyses: dict[str, dict]) -> dict:
    chosen = track["chosen_path"]
    return dict(track, chosen=_copy_info(chosen, analyses.get(chosen)) if chosen else None)


def _track_detail(tracklists: TracklistStore, job_id: str, track: dict) -> TrackDetail:
    key = (track["list_idx"], track["position"])
    candidates = tracklists.candidates(job_id, *key).get(key, [])
    analyses = tracklists.cached_analyses(c["host_path"] for c in candidates)
    items = [TrackCandidate(**_copy_info(c["host_path"], analyses.get(c["host_path"])), score=c["score"],
                            accepted=c["accepted"], chosen=c["host_path"] == track["chosen_path"],
                            source=c["host_path"] == track["located_path"])
             for c in candidates]
    return TrackDetail(**_track_out(track, analyses), candidates=items)


@router.get("/tracklist-jobs/{job_id}/lists", response_model=list[TracklistSummary],
            summary="Listas de una búsqueda")
def list_search_lists(job_id: str, store: JobStore = Depends(get_store),
                      tracklists: TracklistStore = Depends(get_tracklists)) -> list[TracklistSummary]:
    _search_or_404(store, job_id)
    tracks, _ = tracklists.list_tracks(job_id)
    summaries = []
    for item in tracklists.list_tracklists(job_id):
        item_tracks = [track for track in tracks if track["list_idx"] == item["list_idx"]]
        counts = dict.fromkeys(STATES, 0) | {"review": 0}
        for track in item_tracks:
            counts[track["state"]] += 1
            counts["review"] += track["review"]
        outcomes = dict.fromkeys(OUTCOMES, 0) if item["kind"] == KIND_PLAYLIST else {}
        for track in item_tracks:
            if track["outcome"]:
                outcomes[track["outcome"]] += 1
        exported = _exported_tracks(item, item_tracks)
        summaries.append(TracklistSummary(list_idx=item["list_idx"], name=item["name"], file_name=item["file_name"],
                                          sheet_name=item["sheet_name"], ignored_rows=item["ignored_rows"],
                                          kind=item["kind"], counts=counts, outcomes=outcomes,
                                          exported=len(exported),
                                          replaced=sum(path != track["located_path"] for track, path in exported
                                                       if track["source_path"])))
    return summaries


@router.get("/tracklist-jobs/{job_id}/tracks", response_model=TrackPage, summary="Canciones de una búsqueda")
def list_search_tracks(
    job_id: str,
    list_idx: Optional[int] = Query(None, alias="list", ge=0, description="Solo esta lista"),
    state: Optional[list[StateParam]] = Query(None, description="Uno o varios estados"),
    review: Optional[bool] = Query(None, description="true = solo dudosas sin revisar"),
    outcome: Optional[list[OutcomeParam]] = Query(None, description="Resultado de la revisión de una playlist"),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    store: JobStore = Depends(get_store),
    tracklists: TracklistStore = Depends(get_tracklists),
) -> TrackPage:
    _search_or_404(store, job_id)
    tracks, total = tracklists.list_tracks(job_id, list_idx=list_idx, states=state or [], review=review,
                                           offset=offset, limit=limit, outcomes=outcome or [])
    analyses = tracklists.cached_analyses(t["chosen_path"] for t in tracks if t["chosen_path"])
    return TrackPage(items=[Track(**_track_out(t, analyses)) for t in tracks], total=total,
                     offset=offset, limit=limit)


@router.get("/tracklist-jobs/{job_id}/tracks/{list_idx}/{position}", response_model=TrackDetail,
            summary="Una canción con sus candidatos")
def get_search_track(job_id: str, list_idx: int, position: int, store: JobStore = Depends(get_store),
                     tracklists: TracklistStore = Depends(get_tracklists)) -> TrackDetail:
    _search_or_404(store, job_id)
    return _track_detail(tracklists, job_id, _track_or_404(tracklists, job_id, list_idx, position))


@router.put("/tracklist-jobs/{job_id}/tracks/{list_idx}/{position}/choice", response_model=TrackDetail,
            summary="Elegir la copia de una canción",
            description="`host_path` elige ese candidato, `none` indica que ningún candidato es la canción y "
                        "`auto` vuelve a la elección automática. Solo con la búsqueda terminada.")
def choose_track_copy(
    job_id: str, list_idx: int, position: int, choice: TrackChoice,
    store: JobStore = Depends(get_store),
    tracklists: TracklistStore = Depends(get_tracklists),
    manager: JobManager = Depends(get_manager),
) -> TrackDetail:
    job = _search_or_404(store, job_id)
    if manager.is_active(job_id):
        raise HTTPException(status_code=409, detail="Espera a que termine la búsqueda para revisar canciones")
    track = _track_or_404(tracklists, job_id, list_idx, position)

    if sum([choice.host_path is not None, choice.none, choice.auto]) != 1:
        raise HTTPException(status_code=400, detail="Indica una copia, ninguna o la elección automática")
    if choice.host_path is not None:
        key = (list_idx, position)
        candidates = {c["host_path"] for c in tracklists.candidates(job_id, *key).get(key, [])}
        if choice.host_path not in candidates:
            raise HTTPException(status_code=400, detail="Ese archivo no es candidato de la canción")
        manual_choice: Optional[str] = choice.host_path
    else:
        manual_choice = MANUAL_NONE if choice.none else None

    tracklists.set_manual_choice(job_id, list_idx, position, manual_choice)
    reevaluate_track(tracklists, job_id, list_idx, position)
    store.update_progress(job_id, job["processed"], tracklists.state_counts(job_id))
    return _track_detail(tracklists, job_id, tracklists.get_track(job_id, list_idx, position))


def _track_or_404(tracklists: TracklistStore, job_id: str, list_idx: int, position: int) -> dict:
    track = tracklists.get_track(job_id, list_idx, position)
    if track is None:
        raise HTTPException(status_code=404, detail="Canción no encontrada")
    return track


# --- Descargas ----------------------------------------------------------------------

PlaylistFormat = Literal["nml", "m3u8"]
ReportFormat = Literal["csv", "xlsx"]

PLAYLIST_MEDIA_TYPES = {"nml": "application/xml", "m3u8": "audio/x-mpegurl"}
REPORT_MEDIA_TYPES = {"csv": "text/csv; charset=utf-8",
                      "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
# Estados que van al listado de canciones por mejorar
REPORT_STATES = ("low_quality", "not_found")


def boot_volume_name(host_root: Path) -> str:
    """Nombre del disco de arranque: el enlace de /Volumes que apunta a "/".

    Se lee el enlace sin seguirlo. Si no hay ninguno, se usa "Macintosh HD".
    """
    volumes = host_root / "Volumes"
    try:
        for entry in os.scandir(volumes):
            if entry.is_symlink() and os.readlink(entry.path) == "/":
                return entry.name
    except OSError:
        pass
    return DEFAULT_BOOT_VOLUME


def _exported_tracks(item: dict, tracks: list[dict]) -> list[tuple[dict, str]]:
    """Canciones que lleva la playlist de una lista, con la ruta de cada una.

    De un XLSX o CSV, solo las óptimas. Una playlist importada se devuelve
    completa, con la copia elegida o el archivo que ya usaba. Solo faltan las
    canciones sin archivo y las que lo han perdido y tienen una coincidencia
    dudosa, para no meter otra canción sin que el usuario lo sepa.
    """
    if item["kind"] == KIND_PLAYLIST:
        paths = [(t, t["chosen_path"] or t["located_path"]) for t in tracks]
        return [(t, path) for t, path in paths if path and (t["located_path"] or not t["review"])]
    return [(t, t["chosen_path"]) for t in tracks if t["state"] == "optimal"]


def _playlist_tracks(tracklists: TracklistStore, job_id: str, item: dict) -> list[PlaylistTrack]:
    """Canciones de la playlist de una lista, en su orden, con la copia elegida ahora mismo."""
    tracks, _ = tracklists.list_tracks(job_id, list_idx=item["list_idx"])
    exported = _exported_tracks(item, tracks)
    analyses = tracklists.cached_analyses(path for _, path in exported)
    return [PlaylistTrack(host_path=path, artist=t["artist"], title=_full_title(t),
                          duration=(analyses.get(path) or {}).get("duration"))
            for t, path in exported]


def _full_title(track: dict) -> str:
    original = track["extra"].get(ORIGINAL_TITLE)
    if original:
        return original
    return f"{track['title']} ({track['version']})" if track["version"] else track["title"]


def _playlist_file(tracklists: TracklistStore, job_id: str, item: dict, extension: str,
                   boot_volume: str) -> tuple[str, bytes, int]:
    tracks = _playlist_tracks(tracklists, job_id, item)
    name = item["name"] + REVISED_SUFFIX if item["kind"] == KIND_PLAYLIST else item["name"]
    data = to_nml(name, tracks, boot_volume) if extension == "nml" else to_m3u8(tracks)
    return f"{safe_file_name(name)}.{extension}", data, len(tracks)


def _attachment(data: bytes, media_type: str, file_name: str, headers: Optional[dict] = None) -> Response:
    # filename* lleva el nombre en UTF-8 (tildes); filename, una versión ASCII
    ascii_name = file_name.encode("ascii", "replace").decode().replace("?", "_").replace('"', "_")
    disposition = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(file_name)}"
    return Response(content=data, media_type=media_type,
                    headers={"Content-Disposition": disposition, **(headers or {})})


@router.get("/tracklist-jobs/{job_id}/playlists/{list_idx}.{extension}",
            summary="Descargar la playlist de una lista",
            description="`nml` (Traktor Pro 4, Import Playlist) o `m3u8`. Lleva las canciones óptimas (todas, si "
                        "la lista viene de una playlist) en su orden, con la copia elegida al descargar. La cabecera "
                        "`X-Playlist-Tracks` indica cuántas canciones tiene; con 0 la playlist está vacía.")
def download_playlist(job_id: str, list_idx: int, extension: PlaylistFormat,
                      settings: Settings = Depends(get_settings), store: JobStore = Depends(get_store),
                      tracklists: TracklistStore = Depends(get_tracklists)) -> Response:
    _search_or_404(store, job_id)
    item = next((i for i in tracklists.list_tracklists(job_id) if i["list_idx"] == list_idx), None)
    if item is None:
        raise HTTPException(status_code=404, detail="Lista no encontrada")
    file_name, data, count = _playlist_file(tracklists, job_id, item, extension,
                                            boot_volume_name(settings.host_root))
    return _attachment(data, PLAYLIST_MEDIA_TYPES[extension], file_name, {"X-Playlist-Tracks": str(count)})


@router.get("/tracklist-jobs/{job_id}/playlists.zip", summary="Descargar todas las playlists en un .zip",
            description="Un archivo por lista, con el nombre de la lista.")
def download_playlists_zip(job_id: str, format: PlaylistFormat = Query("nml", description="nml o m3u8"),
                           settings: Settings = Depends(get_settings), store: JobStore = Depends(get_store),
                           tracklists: TracklistStore = Depends(get_tracklists)) -> Response:
    _search_or_404(store, job_id)
    boot_volume = boot_volume_name(settings.host_root)
    files = [_playlist_file(tracklists, job_id, item, format, boot_volume)[:2]
             for item in tracklists.list_tracklists(job_id)]
    return _attachment(to_zip(files), "application/zip", f"playlists-{job_id[:8]}-{format}.zip")


@router.get("/tracklist-jobs/{job_id}/report.{extension}", summary="Descargar el listado de canciones por mejorar",
            description="Canciones en baja calidad y no encontradas, en el orden de sus listas. `csv` (con `;`, "
                        "para Excel en español) o `xlsx`.")
def download_report(job_id: str, extension: ReportFormat, store: JobStore = Depends(get_store),
                    tracklists: TracklistStore = Depends(get_tracklists)) -> Response:
    _search_or_404(store, job_id)
    names = {item["list_idx"]: item["name"] for item in tracklists.list_tracklists(job_id)}
    tracks, _ = tracklists.list_tracks(job_id, states=REPORT_STATES)
    analyses = tracklists.cached_analyses(t["chosen_path"] for t in tracks if t["chosen_path"])

    rows = []
    for track in tracks:
        analysis = analyses.get(track["chosen_path"]) or {}
        bitrate = analysis.get("bitrate")
        rows.append(ReportRow(
            list_name=names.get(track["list_idx"], ""), position=track["position"], artist=track["artist"],
            title=track["title"], version=track["version"], state=track["state"], reason=track["reason"],
            host_path=track["chosen_path"] or "", format=analysis.get("format") or "",
            classification=analysis.get("classification") or "",
            bitrate_kbps=round(bitrate / 1000) if bitrate else None, source_path=track["source_path"] or ""))
    data = report_to_csv(rows) if extension == "csv" else report_to_xlsx(rows)
    return _attachment(data, REPORT_MEDIA_TYPES[extension], f"por-mejorar-{job_id[:8]}.{extension}")
