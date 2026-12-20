"""
Acceso seguro a las carpetas de música.

Hay dos tipos de ruta:

- Rutas relativas a una carpeta de la biblioteca ("Albums/2024"). Nunca
  pueden salir de esa carpeta (ni con '..', ni con rutas absolutas, ni
  siguiendo enlaces simbólicos) ni entrar en carpetas ocultas.
- Rutas del host ("/Volumes/Disco/Musica"), tal como las ve el usuario en su
  Mac. Las zonas del host se montan en el contenedor bajo una raíz
  (FMH_HOST_ROOT, /host por defecto) con su misma ruta, así que traducir es
  solo poner o quitar ese prefijo. Una ruta del host solo es válida si queda
  dentro de una de las zonas montadas.
"""

import os
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Callable, Iterator, Optional

from src.config import SUPPORTED_FORMATS
from src.scanner import AudioScanner

# Carpetas del primer nivel de la carpeta de usuario que no se muestran ni se
# aceptan: no empiezan por punto, pero no tienen música y sí datos privados
BLOCKED_USER_FOLDERS = {"Library", "Applications"}
# Carpetas del host que contienen las carpetas de usuario (/Users/ana, /home/ana)
USER_HOME_PARENTS = {"Users", "home"}
# Límite al bajar por carpetas de un único hijo para calcular las zonas
MAX_ZONE_DEPTH = 8


class PathOutsideLibrary(ValueError):
    """La ruta pedida apunta fuera de la biblioteca o de las zonas del host."""


def _is_hidden(part: str) -> bool:
    return part.startswith(".")


def safe_resolve(library_root: Path, relative_path: str) -> Path:
    """Convierte una ruta relativa del cliente en una ruta real dentro de la biblioteca.

    Raises:
        PathOutsideLibrary: si la ruta es absoluta, usa '..', contiene una
            carpeta oculta o, una vez resueltos los enlaces simbólicos, queda
            fuera de la raíz.
    """
    relative = PurePosixPath(relative_path.strip() or ".")
    if relative.is_absolute() or ".." in relative.parts:
        raise PathOutsideLibrary(relative_path)
    if any(_is_hidden(part) for part in relative.parts):
        raise PathOutsideLibrary(relative_path)

    root = library_root.resolve()
    resolved = (root / relative).resolve()
    if not resolved.is_relative_to(root):
        raise PathOutsideLibrary(relative_path)
    # Un enlace simbólico podría llevar a una carpeta oculta dentro de la raíz
    if any(_is_hidden(part) for part in resolved.relative_to(root).parts):
        raise PathOutsideLibrary(relative_path)
    return resolved


def is_inside(library_root: Path, path: Path) -> bool:
    return path.resolve().is_relative_to(library_root.resolve())


def relative_to_library(library_root: Path, path: Path) -> str:
    """Ruta que se muestra al cliente, siempre relativa y con '/'."""
    relative = path.resolve().relative_to(library_root.resolve())
    return relative.as_posix() if relative.parts else ""


def iter_library_files(library_root: Path, folder: Path, recursive: bool,
                       formats: list[str]) -> Iterator[Path]:
    """Archivos de audio de una carpeta, descartando los que salen de la biblioteca."""
    scanner = AudioScanner(str(folder), recursive=recursive, formats=formats or SUPPORTED_FORMATS)
    for path in sorted(scanner.scan()):
        if is_inside(library_root, path):
            yield path


def _list_folder(folder: Path, accept: Callable[[Path], bool]) -> tuple[list[Path], Counter]:
    """Subcarpetas aceptadas y número de archivos de audio (por formato) de una carpeta."""
    directories = []
    counts = Counter({fmt: 0 for fmt in SUPPORTED_FORMATS})

    for entry in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if _is_hidden(entry.name) or not accept(entry):
            continue
        if entry.is_dir():
            directories.append(entry)
        elif entry.is_file() and entry.suffix.lower() in SUPPORTED_FORMATS:
            counts[entry.suffix.lower()] += 1
    return directories, counts


def describe_folder(library_root: Path, folder: Path) -> dict:
    """Subcarpetas y número de archivos de audio (por formato) de una carpeta de la biblioteca."""
    # Saltamos cualquier cosa que apunte fuera de la biblioteca
    directories, counts = _list_folder(folder, lambda entry: is_inside(library_root, entry))

    current = relative_to_library(library_root, folder)
    parent = None if current == "" else relative_to_library(library_root, folder.parent)

    return {
        "path": current,
        "parent": parent,
        "directories": [{"name": d.name, "path": relative_to_library(library_root, d)}
                        for d in directories],
        "audio_files": dict(counts),
    }


# --- Zonas del host -------------------------------------------------------------

def to_host_path(host_root: Path, container_path: Path) -> str:
    """Ruta del host ("/Volumes/Disco") de una ruta del contenedor bajo la raíz del host."""
    relative = container_path.resolve().relative_to(host_root.resolve())
    return "/" + relative.as_posix() if relative.parts else "/"


def _is_blocked_user_folder(host_path: PurePosixPath) -> bool:
    """/Users/ana/Library y similares, en el primer nivel de la carpeta de usuario."""
    parts = host_path.parts  # ('/', 'Users', 'ana', 'Library', ...)
    return (len(parts) >= 4 and parts[1] in USER_HOME_PARENTS
            and parts[3] in BLOCKED_USER_FOLDERS)


def _is_allowed_host_entry(host_root: Path, entry: Path) -> bool:
    """Una entrada se muestra si queda dentro de la raíz del host y no está bloqueada."""
    if not is_inside(host_root, entry):
        return False
    relative = entry.resolve().relative_to(host_root.resolve())
    if any(_is_hidden(part) for part in relative.parts):
        return False
    return not _is_blocked_user_folder(PurePosixPath("/", *relative.parts))


def _visible_entries(host_root: Path, folder: Path) -> list[Path]:
    try:
        entries = list(folder.iterdir())
    except OSError:
        return []
    return [entry for entry in entries
            if not _is_hidden(entry.name) and _is_allowed_host_entry(host_root, entry)]


def host_zones(host_root: Path) -> list[Path]:
    """Zonas de partida de la exploración, como rutas del contenedor.

    Cada carpeta de primer nivel de la raíz del host es una zona, pero se baja
    por las carpetas que solo contienen otra carpeta y no son un punto de
    montaje: si se monta $HOME en /host/Users/ana, la zona es /Users/ana y
    no /Users, que solo existe para contener el montaje.
    """
    if not host_root.is_dir():
        return []

    zones = []
    for entry in sorted(_visible_entries(host_root, host_root), key=lambda p: p.name.lower()):
        if not entry.is_dir():
            continue
        zone = entry
        for _ in range(MAX_ZONE_DEPTH):
            if os.path.ismount(zone):
                break
            # Contamos también las carpetas bloqueadas: una carpeta de usuario
            # con Library y Downloads no es "de un único hijo"
            try:
                children = [child for child in zone.iterdir() if not _is_hidden(child.name)]
            except OSError:
                break
            if (len(children) != 1 or not children[0].is_dir()
                    or not _is_allowed_host_entry(host_root, children[0])):
                break
            zone = children[0]
        zones.append(zone.resolve())
    return zones


def _zone_of(zones: list[Path], path: Path) -> Optional[Path]:
    for zone in zones:
        if path.is_relative_to(zone):
            return zone
    return None


def host_to_container(host_root: Path, host_path: str) -> Path:
    """Traduce una ruta del host a su ruta real en el contenedor.

    No comprueba que exista: un disco desconectado sigue siendo una ruta válida.

    Raises:
        PathOutsideLibrary: si la ruta no es absoluta, usa '..', contiene una
            carpeta oculta o bloqueada, o no queda dentro de ninguna zona.
    """
    text = host_path.strip()
    pure = PurePosixPath(text)
    if not pure.is_absolute():
        raise PathOutsideLibrary(host_path)
    if _is_blocked_user_folder(pure):
        raise PathOutsideLibrary(host_path)

    # safe_resolve ya rechaza '..', ocultas y enlaces que salen de la raíz
    resolved = safe_resolve(host_root, text.lstrip("/"))
    if _is_blocked_user_folder(PurePosixPath(to_host_path(host_root, resolved))):
        raise PathOutsideLibrary(host_path)
    if _zone_of(host_zones(host_root), resolved) is None:
        raise PathOutsideLibrary(host_path)
    return resolved


def describe_host_zones(host_root: Path) -> dict:
    """Vista inicial de la exploración: las zonas montadas."""
    return {
        "path": "",
        "parent": None,
        "directories": [{"name": to_host_path(host_root, zone), "path": to_host_path(host_root, zone)}
                        for zone in host_zones(host_root)],
        "audio_files": {fmt: 0 for fmt in SUPPORTED_FORMATS},
    }


def describe_host_folder(host_root: Path, folder: Path) -> dict:
    """Subcarpetas (con su ruta del host) y audio de una carpeta dentro de una zona.

    El padre de una zona es "", la vista de las zonas de partida.
    """
    zones = host_zones(host_root)
    folder = folder.resolve()
    directories, counts = _list_folder(
        folder,
        lambda entry: (_is_allowed_host_entry(host_root, entry)
                       and _zone_of(zones, entry.resolve()) is not None))

    parent = "" if folder in zones else to_host_path(host_root, folder.parent)
    return {
        "path": to_host_path(host_root, folder),
        "parent": parent,
        "directories": [{"name": d.name, "path": to_host_path(host_root, d)} for d in directories],
        "audio_files": dict(counts),
    }
