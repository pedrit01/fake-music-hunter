"""
Búsqueda de listas en las carpetas de la biblioteca, como obra de JobManager.

Tiene cuatro pasos:
1. Indexar las carpetas elegidas (solo se leen etiquetas de archivos nuevos o cambiados).
2. Emparejar cada canción con los archivos del índice.
3. Analizar los candidatos que no están en la caché de análisis.
4. Elegir la mejor copia de cada canción y guardar su estado.
"""

import asyncio
import logging
import os
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Optional

from mutagen import File as MutagenFile
from mutagen.id3 import ID3

from src.tracklists.matching import FileMatcher, IndexedFile, TrackMatch
from src.tracklists.ranking import Copy, evaluate
from src.web.jobs import FileToAnalyze, JobContext, Work
from src.web.tracklist_store import IndexRow, TracklistStore

logger = logging.getLogger(__name__)

# Formatos que se buscan (m4a y aif no los sabe analizar el detector)
SEARCH_FORMATS = {".mp3", ".flac", ".wav"}

PHASE_INDEXING = "indexing"
PHASE_MATCHING = "matching"
PHASE_ANALYZING = "analyzing"

# Cada cuántos archivos indexados se publica el progreso
INDEX_PROGRESS_EVERY = 500

# Versión de la lectura de etiquetas. Al subirla se releen las de todo el
# índice, aunque los archivos no hayan cambiado (la 2 añade ID3 y RIFF INFO en WAV).
TAGS_VERSION = 2

# Tope de lectura del bloque RIFF INFO, por si un archivo dañado declara un tamaño enorme
MAX_RIFF_INFO_BYTES = 64 * 1024

# (artista, título) de las etiquetas de un archivo; inyectable en los tests
ReadTags = Callable[[Path], tuple[str, str]]

# (lista, posición) de una canción
TrackKey = tuple[int, int]


@dataclass(frozen=True)
class SearchFolder:
    folder_id: str
    host_path: str          # ruta en el Mac, la que se guarda y se exporta
    container_path: Path    # la misma carpeta dentro del contenedor


def empty_search_counts() -> dict[str, int]:
    return {"optimal": 0, "low_quality": 0, "not_found": 0, "pending": 0, "review": 0}


# --- Indexado -----------------------------------------------------------------

def walk_audio_files(folder: Path) -> Iterator[tuple[Path, os.stat_result]]:
    """Archivos de audio de una carpeta y sus subcarpetas, sin ocultos ni enlaces."""
    pending = [folder]
    while pending:
        current = pending.pop()
        try:
            entries = list(os.scandir(current))
        except OSError as error:
            logger.warning("No se puede leer %s: %s", current, error)
            continue
        for entry in sorted(entries, key=lambda e: e.name):
            if entry.name.startswith(".") or entry.is_symlink():
                continue
            if entry.is_dir(follow_symlinks=False):
                pending.append(Path(entry.path))
            elif entry.is_file(follow_symlinks=False) and Path(entry.name).suffix.lower() in SEARCH_FORMATS:
                yield Path(entry.path), entry.stat(follow_symlinks=False)


def read_tags(path: Path) -> tuple[str, str]:
    """Artista y título de las etiquetas; vacíos si no las tiene o no se pueden leer.

    En los WAV se completa con el bloque RIFF INFO (IART, INAM), que es donde
    muchos programas guardan las etiquetas y mutagen no lee.
    """
    artist, title = _mutagen_tags(path)
    if (not artist or not title) and path.suffix.lower() == ".wav":
        info_artist, info_title = read_riff_info(path)
        artist, title = artist or info_artist, title or info_title
    return artist, title


def _mutagen_tags(path: Path) -> tuple[str, str]:
    try:
        audio = MutagenFile(str(path), easy=True)
    except Exception as error:
        logger.debug("Sin etiquetas en %s: %s", path, error)
        return "", ""
    if audio is None or not audio.tags:
        return "", ""

    tags = audio.tags
    # Los WAV traen ID3 "crudo" aunque se pida easy=True: sus claves son marcos (TPE1, TIT2)
    if isinstance(tags, ID3):
        return _id3_text(tags, "TPE1"), _id3_text(tags, "TIT2")

    def first(key: str) -> str:
        values = tags.get(key) or [""]
        return str(values[0]).strip()

    return first("artist"), first("title")


def _id3_text(tags: ID3, frame_id: str) -> str:
    frame = tags.get(frame_id)
    if frame is None or not frame.text:
        return ""
    return str(frame.text[0]).strip()


def read_riff_info(path: Path) -> tuple[str, str]:
    """Artista (IART) y título (INAM) del bloque LIST/INFO de un WAV."""
    try:
        with open(path, "rb") as file:
            header = file.read(12)
            if len(header) < 12 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
                return "", ""
            while True:
                chunk_header = file.read(8)
                if len(chunk_header) < 8:
                    return "", ""
                chunk_id, size = struct.unpack("<4sI", chunk_header)
                padded_size = size + (size & 1)   # los bloques ocupan un número par de bytes
                if chunk_id == b"LIST" and size >= 4:
                    if file.read(4) == b"INFO":
                        fields = _riff_info_fields(file.read(min(size - 4, MAX_RIFF_INFO_BYTES)))
                        return fields.get(b"IART", ""), fields.get(b"INAM", "")
                    file.seek(padded_size - 4, os.SEEK_CUR)
                else:
                    file.seek(padded_size, os.SEEK_CUR)
    except OSError as error:
        logger.debug("No se puede leer RIFF INFO de %s: %s", path, error)
        return "", ""


def _riff_info_fields(body: bytes) -> dict[bytes, str]:
    fields = {}
    offset = 0
    while offset + 8 <= len(body):
        field_id, size = struct.unpack("<4sI", body[offset:offset + 8])
        raw = body[offset + 8:offset + 8 + size].split(b"\0", 1)[0]
        fields[field_id] = _decode_riff_text(raw).strip()
        offset += 8 + size + (size & 1)
    return fields


def _decode_riff_text(raw: bytes) -> str:
    # RIFF no fija la codificación: casi siempre es UTF-8 o Latin-1
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def host_path_of(folder: SearchFolder, path: Path) -> str:
    relative = path.relative_to(folder.container_path).as_posix()
    return folder.host_path.rstrip("/") + "/" + relative


def index_folder(store: TracklistStore, folder: SearchFolder, read_tags: ReadTags = read_tags,
                 on_progress: Optional[Callable[[int], None]] = None) -> list[IndexRow]:
    """Actualiza el índice de una carpeta y devuelve sus filas.

    Solo lee las etiquetas de los archivos nuevos, con otro tamaño o fecha, o
    indexados con una versión anterior de la lectura de etiquetas.
    Los que ya no existen salen del índice y de la caché de análisis.
    """
    known = store.index_rows(folder.host_path)
    rows: list[IndexRow] = []
    changed: list[IndexRow] = []

    for path, stat in walk_audio_files(folder.container_path):
        host_path = host_path_of(folder, path)
        previous = known.get(host_path)
        if (previous and previous.size == stat.st_size and previous.mtime_ns == stat.st_mtime_ns
                and previous.tags_version == TAGS_VERSION):
            rows.append(previous)
        else:
            artist, title = read_tags(path)
            row = IndexRow(host_path, stat.st_size, stat.st_mtime_ns, artist, title, TAGS_VERSION)
            rows.append(row)
            changed.append(row)
        if on_progress and len(rows) % INDEX_PROGRESS_EVERY == 0:
            on_progress(len(rows))

    store.save_index_rows(changed)
    present = {row.host_path for row in rows}
    store.delete_index_rows([path for path in known if path not in present])
    return rows


# --- Búsqueda -------------------------------------------------------------------

def make_search_work(tracklists: TracklistStore, folders: list[SearchFolder],
                     read_tags: ReadTags = read_tags) -> Work:
    """La obra que busca las canciones de un trabajo ya guardado en `tracks`."""

    async def search(context: JobContext) -> None:
        store, job_id = context.store, context.job_id
        store.start_job(job_id, total=0)

        # 1. Indexar
        store.set_phase(job_id, PHASE_INDEXING)
        context.publish()
        files: dict[str, tuple[Path, IndexRow]] = {}
        for folder in folders:
            if context.is_cancelled():
                break
            rows = await asyncio.to_thread(index_folder, tracklists, folder, read_tags)
            for row in rows:
                container_path = folder.container_path / row.host_path[len(folder.host_path.rstrip("/")) + 1:]
                files[row.host_path] = (container_path, row)

        # 2. Emparejar
        store.set_phase(job_id, PHASE_MATCHING)
        context.publish()
        tracks, _ = tracklists.list_tracks(job_id)
        if context.is_cancelled():
            # Sin emparejar, todas las canciones siguen pendientes
            store.set_phase(job_id, None)
            store.update_progress(job_id, 0, tracklists.state_counts(job_id))
            return
        matches = await asyncio.to_thread(_match_all, tracklists, job_id, tracks, files)

        # 3. Analizar lo que no está en la caché
        analyses: dict[str, dict] = {}
        dependents: dict[str, list[TrackKey]] = {}
        for key, match in matches.items():
            for candidate in match.candidates:
                dependents.setdefault(candidate.host_path, []).append(key)
        to_analyze = []
        for host_path in dependents:
            container_path, row = files[host_path]
            cached = tracklists.cached_analysis(host_path, (row.size, row.mtime_ns))
            if cached is not None:
                analyses[host_path] = cached
            else:
                to_analyze.append(FileToAnalyze(path=container_path, display_path=host_path))

        manual = {(track["list_idx"], track["position"]): track["manual_choice"] for track in tracks}

        def evaluate_track(key: TrackKey) -> None:
            match = matches.get(key)
            candidates = [Copy(c.host_path, analyses.get(c.host_path)) for c in match.candidates] if match else []
            accepted = [copy for copy, c in zip(candidates, match.candidates) if c.accepted] if match else []
            result = evaluate(accepted, candidates, manual.get(key))
            tracklists.set_evaluation(job_id, key[0], key[1], result.state, result.reason,
                                      result.chosen.host_path if result.chosen else None)

        for track in tracks:
            evaluate_track((track["list_idx"], track["position"]))

        store.set_phase(job_id, PHASE_ANALYZING)
        store.update_progress(job_id, 0, tracklists.state_counts(job_id), total=len(to_analyze))
        context.publish()
        processed = 0

        def on_result(file: FileToAnalyze, result: dict) -> None:
            nonlocal processed
            processed += 1
            host_path = file.display_path
            analyses[host_path] = result
            _, row = files[host_path]
            tracklists.save_analysis(host_path, (row.size, row.mtime_ns), result)
            for key in dependents[host_path]:
                evaluate_track(key)
            store.update_progress(job_id, processed, tracklists.state_counts(job_id))
            context.publish()

        await context.analyze_many(to_analyze, on_result)

        # 4. Estado final. Si se ha cancelado, lo que falta por analizar queda pendiente
        store.set_phase(job_id, None)
        store.update_progress(job_id, processed, tracklists.state_counts(job_id))

    return search


def reevaluate_track(tracklists: TracklistStore, job_id: str, list_idx: int, position: int,
                     manual_choice: Optional[str]) -> None:
    """Recalcula el estado de una canción con sus candidatos y los análisis guardados.

    Se usa tras una elección manual, cuando el trabajo ya ha terminado.
    """
    candidates = tracklists.candidates(job_id, list_idx, position).get((list_idx, position), [])
    analyses = tracklists.cached_analyses(candidate["host_path"] for candidate in candidates)
    copies = [Copy(candidate["host_path"], analyses.get(candidate["host_path"])) for candidate in candidates]
    accepted = [copy for copy, candidate in zip(copies, candidates) if candidate["accepted"]]
    result = evaluate(accepted, copies, manual_choice)
    tracklists.set_evaluation(job_id, list_idx, position, result.state, result.reason,
                              result.chosen.host_path if result.chosen else None)


def _match_all(tracklists: TracklistStore, job_id: str, tracks: list[dict],
               files: dict[str, tuple[Path, IndexRow]]) -> dict[TrackKey, TrackMatch]:
    matcher = FileMatcher(IndexedFile(host_path, row.tag_artist, row.tag_title)
                          for host_path, (_, row) in files.items())
    matches = {}
    for track in tracks:
        key = (track["list_idx"], track["position"])
        match = matcher.match(track["artist"], track["title"], track["version"])
        tracklists.save_candidates(job_id, key[0], key[1],
                                   [(c.host_path, c.score, c.accepted) for c in match.candidates],
                                   match.confidence)
        matches[key] = match
    return matches
