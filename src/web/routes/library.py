"""
Biblioteca de música: exploración del host, carpetas de la biblioteca y
navegación dentro de cada carpeta.

La biblioteca la forman la carpeta fija /music (si está montada) y las
carpetas del host que el usuario añade desde la web. Todo es de solo lectura.
"""

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response

from src.web.dependencies import get_settings, get_store
from src.web.paths import (PathOutsideLibrary, describe_folder, describe_host_folder,
                           describe_host_zones, host_to_container, host_zones,
                           relative_to_library, safe_resolve, to_host_path)
from src.web.schemas import AddFolderRequest, HostFolder, LibraryFolder, LibraryFolderEntry
from src.web.settings import Settings
from src.web.store import FolderAlreadyExists, JobStore

router = APIRouter(tags=["biblioteca"])

# Identificador de la carpeta fija /music, que no se guarda en la base de datos
MUSIC_FOLDER_ID = "music"

OUTSIDE_ZONES_DETAIL = ("Esa ruta no es accesible desde el contenedor: no está dentro de los discos "
                        "ni de la carpeta de usuario montados, o es una carpeta oculta o del sistema")


@dataclass
class ResolvedFolder:
    """Una carpeta pedida por el cliente, ya validada."""
    root: Path                 # carpeta de la biblioteca, en el contenedor
    folder: Path               # subcarpeta pedida, en el contenedor
    host_path: Optional[str]   # ruta del host de la subcarpeta (None en /music)


# --- Utilidades compartidas con los trabajos -----------------------------------

def _folder_root(settings: Settings, store: JobStore, folder_id: str) -> tuple[Path, Optional[str]]:
    """Ruta en el contenedor y ruta del host de una carpeta de la biblioteca."""
    if folder_id == MUSIC_FOLDER_ID:
        if not settings.library_available:
            raise HTTPException(status_code=503, detail="No hay ninguna biblioteca de música configurada")
        return settings.library_root, None

    entry = store.get_folder(folder_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="La carpeta no está en la biblioteca")
    try:
        root = host_to_container(settings.host_root, entry["host_path"])
    except PathOutsideLibrary:
        root = None
    if root is None or not root.is_dir():
        raise HTTPException(status_code=404,
                            detail=f"La carpeta {entry['host_path']} no está disponible "
                                   "(¿está el disco desconectado?)")
    return root, entry["host_path"]


def resolve_library_folder(settings: Settings, store: JobStore, folder_id: str,
                           relative_path: str) -> ResolvedFolder:
    """Valida una carpeta pedida por el cliente y devuelve sus rutas reales.

    Lo usan tanto la navegación como la creación de trabajos.
    """
    root, root_host_path = _folder_root(settings, store, folder_id)
    try:
        folder = safe_resolve(root, relative_path)
    except PathOutsideLibrary:
        raise HTTPException(status_code=400, detail="La ruta está fuera de la biblioteca")
    if not folder.is_dir():
        raise HTTPException(status_code=404, detail="La carpeta no existe")

    host_path = None
    if root_host_path is not None:
        relative = relative_to_library(root, folder)
        host_path = str(PurePosixPath(root_host_path, relative)) if relative else root_host_path
    return ResolvedFolder(root=root, folder=folder, host_path=host_path)


def list_library_folders(settings: Settings, store: JobStore) -> list[LibraryFolderEntry]:
    """Carpetas de la biblioteca con su disponibilidad actual, la fija primero."""
    folders = []
    if settings.library_available:
        folders.append(LibraryFolderEntry(id=MUSIC_FOLDER_ID, name="Biblioteca (/music)", host_path=None,
                                          available=True, fixed=True))
    for entry in store.list_folders():
        folders.append(LibraryFolderEntry(id=entry["id"], name=entry["name"], host_path=entry["host_path"],
                                          available=_is_available(settings, entry["host_path"]),
                                          fixed=False))
    return folders


def _is_available(settings: Settings, host_path: str) -> bool:
    try:
        return host_to_container(settings.host_root, host_path).is_dir()
    except PathOutsideLibrary:
        return False


def _resolve_host_folder(settings: Settings, host_path: str) -> Path:
    """Valida una ruta del host que manda el cliente y devuelve su ruta en el contenedor."""
    if not host_zones(settings.host_root):
        raise HTTPException(status_code=503, detail="No hay ninguna zona del host montada para explorar")
    try:
        folder = host_to_container(settings.host_root, host_path)
    except PathOutsideLibrary:
        raise HTTPException(status_code=400, detail=OUTSIDE_ZONES_DETAIL)
    if not folder.is_dir():
        raise HTTPException(status_code=404, detail=f"La carpeta {host_path.strip()} no existe")
    return folder


# --- Exploración del host -------------------------------------------------------

@router.get("/host", response_model=HostFolder, summary="Explorar las carpetas del host",
            description="Sin `path`, devuelve las zonas del host montadas (discos y carpeta de usuario). "
                        "Con `path` (una ruta del host, p. ej. `/Volumes/Disco`), sus subcarpetas y su "
                        "recuento de audio. Solo lectura; las carpetas ocultas no se muestran.")
def browse_host(path: str = "", settings: Settings = Depends(get_settings)) -> HostFolder:
    if not path.strip():
        if not host_zones(settings.host_root):
            raise HTTPException(status_code=503, detail="No hay ninguna zona del host montada para explorar")
        return HostFolder(**describe_host_zones(settings.host_root))
    folder = _resolve_host_folder(settings, path)
    return HostFolder(**describe_host_folder(settings.host_root, folder))


# --- Carpetas de la biblioteca ----------------------------------------------------

@router.get("/library/folders", response_model=list[LibraryFolderEntry],
            summary="Carpetas de la biblioteca",
            description="Incluye la carpeta fija /music si está montada. `available` se calcula al listar.")
def get_library_folders(settings: Settings = Depends(get_settings),
                        store: JobStore = Depends(get_store)) -> list[LibraryFolderEntry]:
    return list_library_folders(settings, store)


@router.post("/library/folders", response_model=LibraryFolderEntry, status_code=201,
             summary="Añadir una carpeta del host a la biblioteca",
             description="400 si está fuera de las zonas montadas o es oculta, 404 si no existe, "
                         "409 si ya está en la biblioteca.")
def add_library_folder(request: AddFolderRequest, settings: Settings = Depends(get_settings),
                       store: JobStore = Depends(get_store)) -> LibraryFolderEntry:
    folder = _resolve_host_folder(settings, request.host_path)
    # Guardamos la ruta ya normalizada, para que dos formas de escribirla no se dupliquen
    host_path = to_host_path(settings.host_root, folder)
    try:
        entry = store.add_folder(host_path, name=PurePosixPath(host_path).name or host_path)
    except FolderAlreadyExists:
        raise HTTPException(status_code=409, detail=f"La carpeta {host_path} ya está en la biblioteca")
    return LibraryFolderEntry(id=entry["id"], name=entry["name"], host_path=entry["host_path"],
                              available=True, fixed=False)


@router.delete("/library/folders/{folder_id}", status_code=204,
               summary="Quitar una carpeta de la biblioteca",
               description="No borra ningún archivo del disco ni los análisis ya hechos. "
                           "La carpeta fija /music no se puede quitar (400).")
def remove_library_folder(folder_id: str, store: JobStore = Depends(get_store)) -> Response:
    if folder_id == MUSIC_FOLDER_ID:
        raise HTTPException(status_code=400, detail="La carpeta /music es fija y no se puede quitar")
    if not store.remove_folder(folder_id):
        raise HTTPException(status_code=404, detail="La carpeta no está en la biblioteca")
    return Response(status_code=204)


# --- Navegación dentro de una carpeta ---------------------------------------------

@router.get("/library", response_model=LibraryFolder, summary="Contenido de una carpeta de la biblioteca",
            description="`path` es relativa a la carpeta `folder_id` (por defecto, /music).")
def browse_library(path: str = "", folder_id: str = MUSIC_FOLDER_ID,
                   settings: Settings = Depends(get_settings),
                   store: JobStore = Depends(get_store)) -> LibraryFolder:
    resolved = resolve_library_folder(settings, store, folder_id, path)
    return LibraryFolder(**describe_folder(resolved.root, resolved.folder))
