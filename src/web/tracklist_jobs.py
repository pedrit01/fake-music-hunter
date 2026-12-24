"""
Búsqueda de listas en las carpetas de la biblioteca, como obra de JobManager.

Tiene cuatro pasos:
1. Indexar las carpetas elegidas (solo se leen etiquetas de archivos nuevos o cambiados).
2. En las playlists, analizar el archivo que ya usa cada canción. Si es óptimo, se conserva.
3. Emparejar las demás canciones con los archivos del índice.
4. Analizar los candidatos que no están en la caché, elegir la mejor copia y guardar el estado.
"""

import asyncio
import logging
import os
import struct
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable, Iterator, Optional

from mutagen import File as MutagenFile
from mutagen.id3 import ID3

from src.config import CLASS_ERROR
from src.tracklists.matching import (CONFIDENCE_REVIEW, CONFIDENCE_SURE, Candidate, FileMatcher, IndexedFile,
                                     TrackMatch)
from src.tracklists.normalize import split_title_version
from src.tracklists.playlists import names_from_path
from src.tracklists.ranking import (STATE_OPTIMAL, STATE_PENDING, Copy, Evaluation, evaluate,
                                    evaluate_playlist_track, improves, quality_of)
from src.web.jobs import FileToAnalyze, JobContext, Work
from src.web.tracklist_store import IndexRow, TracklistStore

logger = logging.getLogger(__name__)

# Formatos que se buscan (m4a y aif no los sabe analizar el detector)
SEARCH_FORMATS = {".mp3", ".flac", ".wav"}

PHASE_INDEXING = "indexing"
PHASE_REVIEWING = "reviewing"   # archivos que ya usan las playlists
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

# Ruta en el contenedor de un archivo del Mac, o None si no existe o no se puede leer
FindFile = Callable[[str], Optional[Path]]

# (lista, posición) de una canción
TrackKey = tuple[int, int]

# Archivos conocidos por su ruta en el Mac: ruta en el contenedor y datos del índice
Files = dict[str, tuple[Path, IndexRow]]

# Puntuación del archivo que ya usa la playlist
SOURCE_SCORE = 100.0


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
                     read_tags: ReadTags = read_tags, find_file: FindFile = lambda host_path: None) -> Work:
    """La obra que busca las canciones de un trabajo ya guardado en `tracks`.

    Args:
        find_file: da la ruta en el contenedor de un archivo del Mac que está
            fuera de las carpetas elegidas, o None si no se puede leer.
    """

    async def search(context: JobContext) -> None:
        store, job_id = context.store, context.job_id
        store.start_job(job_id, total=0)

        # 1. Indexar
        store.set_phase(job_id, PHASE_INDEXING)
        context.publish()
        files: Files = {}
        for folder in folders:
            if context.is_cancelled():
                break
            rows = await asyncio.to_thread(index_folder, tracklists, folder, read_tags)
            for row in rows:
                container_path = folder.container_path / row.host_path[len(folder.host_path.rstrip("/")) + 1:]
                files[row.host_path] = (container_path, row)

        tracks, _ = tracklists.list_tracks(job_id)
        if context.is_cancelled():
            # Sin emparejar, todas las canciones siguen pendientes
            store.set_phase(job_id, None)
            store.update_progress(job_id, 0, tracklists.state_counts(job_id))
            return
        library = list(files.values())
        await asyncio.to_thread(_locate_sources, tracklists, job_id, tracks, files, read_tags, find_file)

        analyses: dict[str, dict] = {}
        processed = total = 0

        def load_cached(host_paths: Iterable[str]) -> None:
            for host_path in host_paths:
                _, row = files[host_path]
                cached = tracklists.cached_analysis(host_path, (row.size, row.mtime_ns))
                if cached is not None:
                    analyses[host_path] = cached

        async def analyze(host_paths: Iterable[str], on_analyzed: Callable[[str], None]) -> None:
            """Analiza los archivos y avisa de cada uno."""
            nonlocal processed, total
            to_analyze = []
            for host_path in host_paths:
                container_path, _ = files[host_path]
                if container_path.suffix.lower() not in SEARCH_FORMATS:
                    save(host_path, _unsupported_analysis(container_path))
                    on_analyzed(host_path)
                else:
                    to_analyze.append(FileToAnalyze(path=container_path, display_path=host_path))
            total += len(to_analyze)
            store.update_progress(job_id, processed, tracklists.state_counts(job_id), total=total)
            context.publish()

            def on_result(file: FileToAnalyze, result: dict) -> None:
                nonlocal processed
                processed += 1
                save(file.display_path, result)
                on_analyzed(file.display_path)
                store.update_progress(job_id, processed, tracklists.state_counts(job_id))
                context.publish()

            await context.analyze_many(to_analyze, on_result)

        def save(host_path: str, result: dict) -> None:
            _, row = files[host_path]
            analyses[host_path] = result
            tracklists.save_analysis(host_path, (row.size, row.mtime_ns), result)

        # 2. Revisar los archivos que ya usan las playlists. Los óptimos se
        # conservan y no hace falta buscarles otras copias
        kept: set[TrackKey] = set()
        by_source: dict[str, list[dict]] = {}
        for track in tracks:
            if track["located_path"]:
                by_source.setdefault(track["located_path"], []).append(track)

        def on_source_analyzed(host_path: str) -> None:
            source = Copy(host_path, analyses[host_path])
            for track in by_source[host_path]:
                if track["manual_choice"] in (None, host_path) and quality_of(source)[0] == STATE_OPTIMAL:
                    key = _key(track)
                    kept.add(key)
                    tracklists.save_candidates(job_id, *key, [(host_path, SOURCE_SCORE, True)], CONFIDENCE_SURE)
                    _save_evaluation(tracklists, job_id, key,
                                     evaluate_playlist_track(source, [], [source], track["manual_choice"]))

        if by_source:
            store.set_phase(job_id, PHASE_REVIEWING)
            load_cached(by_source)
            for host_path in by_source:
                if host_path in analyses:
                    on_source_analyzed(host_path)
            await analyze([path for path in by_source if path not in analyses], on_source_analyzed)

        # 3. Emparejar el resto. Si se ha cancelado, siguen pendientes
        to_match = [track for track in tracks if _key(track) not in kept]
        if to_match and not context.is_cancelled():
            store.set_phase(job_id, PHASE_MATCHING)
            context.publish()
            matches = await asyncio.to_thread(_match_all, tracklists, job_id, to_match, library)

            # 4. Analizar los candidatos y elegir la mejor copia de cada canción
            dependents: dict[str, list[dict]] = {}
            for track in to_match:
                for candidate in matches[_key(track)].candidates:
                    dependents.setdefault(candidate.host_path, []).append(track)

            def evaluate_track(track: dict) -> None:
                key = _key(track)
                candidates = [(c.host_path, c.accepted) for c in matches[key].candidates]
                _evaluate_and_save(tracklists, job_id, track, candidates, matches[key].confidence, analyses)

            def on_candidate_analyzed(host_path: str) -> None:
                for track in dependents[host_path]:
                    evaluate_track(track)

            store.set_phase(job_id, PHASE_ANALYZING)
            load_cached(dependents)
            for track in to_match:
                evaluate_track(track)
            await analyze([path for path in dependents if path not in analyses], on_candidate_analyzed)

        # Estado final. Si se ha cancelado, lo que falta por analizar queda pendiente
        store.set_phase(job_id, None)
        store.update_progress(job_id, processed, tracklists.state_counts(job_id), total=total)

    return search


def _key(track: dict) -> TrackKey:
    return track["list_idx"], track["position"]


def _unsupported_analysis(path: Path) -> dict:
    """Resultado de un archivo de una playlist que el detector no sabe analizar (M4A, AIFF…)."""
    extension = path.suffix.lower()
    return {"file_name": path.name, "format": extension, "classification": CLASS_ERROR,
            "duration": _read_duration(path), "reason": f"Formato {extension.lstrip('.').upper()} no admitido"}


def _read_duration(path: Path) -> Optional[float]:
    """Duración en segundos, que hace falta para saber si otra copia es la misma versión."""
    try:
        audio = MutagenFile(path)
        return float(audio.info.length) if audio else None
    except Exception as error:   # mutagen lanza de todo con archivos dañados
        logger.warning("No se ha podido leer la duración de %s: %s", path, error)
        return None


# --- Archivos de las playlists ------------------------------------------------------

def _locate_sources(tracklists: TracklistStore, job_id: str, tracks: list[dict], files: Files,
                    read_tags: ReadTags, find_file: FindFile) -> None:
    """Busca el archivo de cada canción de una playlist y lo anota en `located_path`.

    Primero en su ruta. Si no está (movido, de Windows o con ruta relativa),
    vale el único archivo de las carpetas elegidas con exactamente ese nombre.
    Los archivos de fuera de las carpetas se añaden a `files`.
    """
    # macOS puede dar las tildes descompuestas: se compara siempre en NFC
    by_path = {_nfc(path): path for path in files}
    by_name: dict[str, list[str]] = {}
    for path in files:
        by_name.setdefault(_nfc(PurePosixPath(path).name), []).append(path)

    playlist_tracks = [track for track in tracks if track["source_path"]]
    for track in playlist_tracks:
        source_path = track["source_path"]
        located = by_path.get(_nfc(source_path)) or _outside_file(source_path, files, read_tags, find_file)
        if located is None:
            same_name = by_name.get(_nfc(PurePosixPath(source_path).name), [])
            located = same_name[0] if len(same_name) == 1 else None
        track["located_path"] = located
        if located and (track["artist"], track["title"]) == _split_names(source_path)[:2]:
            _use_tags(track, files[located][1])
    tracklists.set_located(job_id, playlist_tracks)


def _outside_file(host_path: str, files: Files, read_tags: ReadTags, find_file: FindFile) -> Optional[str]:
    container_path = find_file(host_path)
    if container_path is None:
        return None
    if host_path not in files:
        stat = container_path.stat()
        artist, title = read_tags(container_path)
        files[host_path] = (container_path, IndexRow(host_path, stat.st_size, stat.st_mtime_ns, artist, title))
    return host_path


def _split_names(source_path: str) -> tuple[str, str, str]:
    artist, full_title = names_from_path(source_path)
    return (artist, *split_title_version(full_title))


def _use_tags(track: dict, row: IndexRow) -> None:
    """Sin nombres en la lista (M3U sin #EXTINF), las etiquetas son mejores que el nombre del archivo."""
    if row.tag_artist and row.tag_title:
        track["artist"] = row.tag_artist
        track["title"], track["version"] = split_title_version(row.tag_title)


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


# --- Evaluación ----------------------------------------------------------------------

def _evaluate_and_save(tracklists: TracklistStore, job_id: str, track: dict, candidates: list[tuple[str, bool]],
                       confidence: Optional[str], analyses: dict[str, dict]) -> None:
    """Elige la copia de una canción entre sus candidatos (ruta, aceptado) y guarda su estado."""
    copies = [Copy(path, analyses.get(path)) for path, _ in candidates]
    accepted = [copy for copy, (_, is_accepted) in zip(copies, candidates) if is_accepted]
    source_path, manual_choice = track["located_path"], track["manual_choice"]
    if not source_path:
        _save_evaluation(tracklists, job_id, _key(track), evaluate(accepted, copies, manual_choice))
        return

    source = Copy(source_path, analyses.get(source_path))
    alternatives = [copy for copy in accepted if copy.host_path != source_path]
    sure = confidence != CONFIDENCE_REVIEW
    result = evaluate_playlist_track(source, alternatives, copies, manual_choice, sure)
    _save_evaluation(tracklists, job_id, _key(track), result)
    if result.state != STATE_PENDING and not manual_choice:
        # Hay que revisarla si queda una copia mejor que no se ha elegido por ser dudosa
        unresolved = result.chosen == source and any(improves(copy, source) for copy in alternatives)
        tracklists.set_confidence(job_id, *_key(track), CONFIDENCE_REVIEW if unresolved else CONFIDENCE_SURE)


def _save_evaluation(tracklists: TracklistStore, job_id: str, key: TrackKey, result: Evaluation) -> None:
    tracklists.set_evaluation(job_id, *key, result.state, result.reason,
                              result.chosen.host_path if result.chosen else None)


def reevaluate_track(tracklists: TracklistStore, job_id: str, list_idx: int, position: int) -> None:
    """Recalcula el estado de una canción con sus candidatos y los análisis guardados.

    Se usa tras una elección manual, cuando el trabajo ya ha terminado.
    """
    track = tracklists.get_track(job_id, list_idx, position)
    candidates = tracklists.candidates(job_id, list_idx, position).get((list_idx, position), [])
    analyses = tracklists.cached_analyses(candidate["host_path"] for candidate in candidates)
    _evaluate_and_save(tracklists, job_id, track, [(c["host_path"], c["accepted"]) for c in candidates],
                       track["confidence"], analyses)


def _match_all(tracklists: TracklistStore, job_id: str, tracks: list[dict],
               library: list[tuple[Path, IndexRow]]) -> dict[TrackKey, TrackMatch]:
    matcher = FileMatcher(IndexedFile(row.host_path, row.tag_artist, row.tag_title) for _, row in library)
    matches = {}
    for track in tracks:
        match = matcher.match(track["artist"], track["title"], track["version"], exclude=track["located_path"])
        if track["located_path"]:
            match = _with_source(match, track["located_path"])
        tracklists.save_candidates(job_id, *_key(track),
                                   [(c.host_path, c.score, c.accepted) for c in match.candidates],
                                   match.confidence)
        matches[_key(track)] = match
    return matches


def _with_source(match: TrackMatch, source_path: str) -> TrackMatch:
    """Pone primero el archivo de la playlist: el usuario ya decidió que es esa canción."""
    source = Candidate(host_path=source_path, score=SOURCE_SCORE, title_similarity=1.0, artist_found=True,
                       version_exact=True, accepted=True)
    return TrackMatch(candidates=[source, *match.candidates],
                      confidence=match.confidence if match.accepted else CONFIDENCE_SURE, trimmed=match.trimmed)
