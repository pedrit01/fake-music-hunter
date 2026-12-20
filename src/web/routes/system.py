"""
Estado del servicio.
"""

from fastapi import APIRouter, Depends

from src import __version__
from src.web.dependencies import get_settings, get_store
from src.web.routes.library import list_library_folders
from src.web.schemas import Health
from src.web.settings import Settings
from src.web.store import JobStore

router = APIRouter(tags=["sistema"])


@router.get("/health", response_model=Health, summary="Estado del servicio")
def health(settings: Settings = Depends(get_settings), store: JobStore = Depends(get_store)) -> Health:
    host_browsing = settings.host_browsing_available
    # La biblioteca está disponible si hay alguna carpeta que analizar o
    # zonas del host desde las que añadirlas
    any_folder = any(folder.available for folder in list_library_folders(settings, store))
    return Health(status="ok", version=__version__, library_available=any_folder or host_browsing,
                  host_browsing_available=host_browsing, max_upload_mb=settings.max_upload_mb)
