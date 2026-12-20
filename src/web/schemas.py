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
