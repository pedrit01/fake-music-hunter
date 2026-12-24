"""
Lectura de playlists ya hechas: NML de Traktor y M3U/M3U8.

A diferencia de un XLSX, una playlist dice qué archivo usa cada canción. Esa
ubicación se guarda en `TrackRow.source_path` tal como sirve para buscarlo:
la ruta en el Mac o, si no la hay (discos de Windows, rutas relativas), la
que traiga la lista, de la que solo se aprovechará el nombre del archivo.
"""

import io
import re
import xml.etree.ElementTree as ElementTree
from pathlib import PurePath, PurePosixPath
from typing import Optional
from urllib.parse import unquote

from src.tracklists.exporters import DEFAULT_BOOT_VOLUME
from src.tracklists.normalize import split_title_version, strip_track_prefix
from src.tracklists.reader import (KIND_PLAYLIST, MAX_FILE_BYTES, MAX_ROWS, Tracklist, TracklistError, TrackRow,
                                   decode_text)

NML_EXTENSION = ".nml"
M3U_EXTENSIONS = {".m3u", ".m3u8"}
PLAYLIST_EXTENSIONS = M3U_EXTENSIONS | {NML_EXTENSION}

# La colección de Traktor guarda todas las pistas: ocupa mucho más que una lista
MAX_NML_BYTES = 64 * 1024 * 1024

# Carpeta raíz de las playlists de Traktor; no forma parte de su nombre
_ROOT_FOLDER = "$ROOT"
# "C" o "C:", el volumen de una pista de Traktor en Windows
_WINDOWS_VOLUME = re.compile(r"^[A-Za-z]:?$")
_WINDOWS_PATH = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\)")
_EXTINF = re.compile(r"^#EXTINF:[^,]*,(.*)$", re.IGNORECASE)

# Dato extra con el título original, si al separar la versión no se puede recomponer igual
ORIGINAL_TITLE = "Título en la playlist"


def is_playlist(file_name: str) -> bool:
    return PurePath(file_name).suffix.lower() in PLAYLIST_EXTENSIONS


def max_bytes(file_name: str) -> int:
    return MAX_NML_BYTES if PurePath(file_name).suffix.lower() == NML_EXTENSION else MAX_FILE_BYTES


def read_playlists(file_name: str, data: bytes, boot_volume: str = DEFAULT_BOOT_VOLUME) -> list[Tracklist]:
    """Lee un .nml, .m3u o .m3u8 y devuelve sus playlists con canciones.

    Raises:
        TracklistError: archivo dañado, sin playlists o por encima de los límites.
    """
    limit = max_bytes(file_name)
    if len(data) > limit:
        raise TracklistError(f"{file_name}: supera el tamaño máximo de {limit // (1024 * 1024)} MB")
    if PurePath(file_name).suffix.lower() == NML_EXTENSION:
        playlists = _read_nml(file_name, data, boot_volume)
    else:
        playlists = [_read_m3u(file_name, data)]

    playlists = [playlist for playlist in playlists if playlist.tracks]
    if not playlists:
        raise TracklistError(f"{file_name}: no tiene ninguna playlist con canciones")
    for playlist in playlists:
        if len(playlist.tracks) > MAX_ROWS:
            raise TracklistError(f"{file_name}: la playlist {playlist.name} tiene más de {MAX_ROWS} canciones")
    return playlists


# --- NML ---------------------------------------------------------------------------

def _read_nml(file_name: str, data: bytes, boot_volume: str) -> list[Tracklist]:
    # Traktor no usa DOCTYPE; rechazarlo evita las entidades XML
    if b"<!DOCTYPE" in data:
        raise TracklistError(f"{file_name}: no es una playlist de Traktor válida")
    try:
        names, playlists = _parse_nml(data)
    except ElementTree.ParseError:
        raise TracklistError(f"{file_name}: el archivo está dañado o no es una playlist de Traktor")

    tracklists = []
    used: set[str] = set()
    for folders, name, keys in playlists:
        # La ruta dentro de Traktor identifica la playlist, como la hoja en un libro
        path = _unique("/".join([*folders, name]), used)
        tracks = [_nml_track(position, key, names, boot_volume) for position, key in enumerate(keys, start=1)]
        tracklists.append(_playlist(file_name, path, name, tracks))
    return tracklists


def _parse_nml(data: bytes) -> tuple[dict[str, tuple[str, str]], list[tuple[list[str], str, list[str]]]]:
    """(artista y título por clave de pista, playlists como carpetas, nombre y claves).

    Se lee por partes y se vacía cada entrada ya usada: la colección trae los
    CUE y la huella de miles de pistas, que aquí no hacen falta.
    """
    names: dict[str, tuple[str, str]] = {}
    playlists: list[tuple[list[str], str, list[str]]] = []
    nodes: list[str] = []
    keys: list[str] = []

    for event, element in ElementTree.iterparse(io.BytesIO(data), events=("start", "end")):
        if event == "start":
            if element.tag == "NODE":
                nodes.append(element.get("NAME", ""))
            elif element.tag == "PLAYLIST":
                keys = []
            continue
        if element.tag == "ENTRY":
            location, primary_key = element.find("LOCATION"), element.find("PRIMARYKEY")
            if location is not None:
                key = "".join(location.get(part, "") for part in ("VOLUME", "DIR", "FILE"))
                names[key] = (element.get("ARTIST", "").strip(), element.get("TITLE", "").strip())
            elif primary_key is not None and primary_key.get("KEY"):
                keys.append(primary_key.get("KEY"))
            element.clear()
        elif element.tag == "PLAYLIST":
            folders = [node for node in nodes[:-1] if node != _ROOT_FOLDER]
            playlists.append((folders, nodes[-1] if nodes else "", keys))
        elif element.tag == "NODE":
            nodes.pop()
    return names, playlists


def _nml_track(position: int, key: str, names: dict[str, tuple[str, str]], boot_volume: str) -> TrackRow:
    source_path = path_from_traktor_key(key, boot_volume)
    artist, title = names.get(key, ("", ""))
    if not title:
        artist, title = names_from_path(source_path)
    return _track(position, artist, title, source_path)


def path_from_traktor_key(key: str, boot_volume: str = DEFAULT_BOOT_VOLUME) -> str:
    """Ruta en el Mac de una clave de Traktor; la inversa de `exporters.traktor_key`.

    `TRAKTOR_NVME/:Musica/:a.flac` → `/Volumes/TRAKTOR_NVME/Musica/a.flac`.
    Las de Windows quedan como `C:/Music/a.flac`, que no existe en el Mac.
    """
    volume, *parts = [part for part in key.split("/:") if part]
    path = "/".join(parts)
    if _WINDOWS_VOLUME.match(volume):
        return f"{volume[0]}:/{path}"
    if volume == boot_volume:
        return f"/{path}"
    return f"/Volumes/{volume}/{path}"


# --- M3U ---------------------------------------------------------------------------

def _read_m3u(file_name: str, data: bytes) -> Tracklist:
    if b"\0" in data:
        raise TracklistError(f"{file_name}: no es una playlist M3U válida")
    tracks: list[TrackRow] = []
    label: Optional[str] = None
    for line in decode_text(data).splitlines():
        line = line.strip()
        extinf = _EXTINF.match(line)
        if extinf:
            label = extinf.group(1).strip()
        if not line or line.startswith("#"):
            continue
        source_path = _m3u_path(line)
        if source_path is not None:
            artist, title = _names_from_label(label) if label else names_from_path(source_path)
            tracks.append(_track(len(tracks) + 1, artist, title, source_path))
        label = None
    return _playlist(file_name, None, PurePath(file_name).stem, tracks)


def _m3u_path(line: str) -> Optional[str]:
    """La ruta de una línea, con `/`; None si es una dirección de internet."""
    if line.lower().startswith("file://"):
        return unquote(re.sub(r"^file://(?:localhost)?", "", line, flags=re.IGNORECASE))
    if "://" in line:
        return None
    if _WINDOWS_PATH.match(line) or ("\\" in line and "/" not in line):
        return line.replace("\\", "/")
    return line


# --- Nombres ------------------------------------------------------------------------

def names_from_path(path: str) -> tuple[str, str]:
    """Artista y título por el nombre del archivo.

    `01_vortex_-_its_ecstasy.flac` → ("vortex", "its ecstasy").
    """
    stem = strip_track_prefix(PurePosixPath(path).stem.replace("_", " ").strip())
    return _names_from_label(stem.strip(" -"))


def _names_from_label(label: str) -> tuple[str, str]:
    artist, separator, title = label.partition(" - ")
    if separator and artist.strip() and title.strip():
        return artist.strip(), title.strip()
    return "", label.strip()


def _track(position: int, artist: str, full_title: str, source_path: str) -> TrackRow:
    title, version = split_title_version(full_title)
    rebuilt = f"{title} ({version})" if version else title
    extra = {} if rebuilt == full_title else {ORIGINAL_TITLE: full_title}
    return TrackRow(position=position, artist=artist, title=title, version=version, extra=extra,
                    source_path=source_path)


def _playlist(file_name: str, sheet_name: Optional[str], name: str, tracks: list[TrackRow]) -> Tracklist:
    return Tracklist(file_name=file_name, sheet_name=sheet_name, name=name, columns=[], mapping=None,
                     tracks=tracks, ignored_rows=0, kind=KIND_PLAYLIST)


def _unique(name: str, used: set[str]) -> str:
    unique, number = name, 2
    while unique in used:
        unique, number = f"{name} ({number})", number + 1
    used.add(unique)
    return unique
