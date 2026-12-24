"""
Exportación de una búsqueda: playlists de Traktor (NML) y M3U8, y listado
de canciones por mejorar en CSV y XLSX.

El formato NML imita el de la colección de Traktor Pro 4.5.1: cada pista
se identifica por su volumen y su ruta con `/:` como separador, y la
playlist apunta a las pistas con la misma clave.
"""

import csv
import io
import re
import uuid
import zipfile
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Iterable, Optional

# Nombre del disco de arranque si no se puede averiguar
DEFAULT_BOOT_VOLUME = "Macintosh HD"


@dataclass(frozen=True)
class PlaylistTrack:
    host_path: str              # ruta en el Mac
    artist: str
    title: str
    duration: Optional[float] = None   # segundos


@dataclass(frozen=True)
class ReportRow:
    list_name: str
    position: int
    artist: str
    title: str
    version: str
    state: str
    reason: str
    host_path: str = ""
    format: str = ""
    classification: str = ""
    bitrate_kbps: Optional[int] = None
    source_path: str = ""       # archivo que usaba la playlist importada


REPORT_HEADERS = ["Lista", "Posición", "Artista", "Título", "Versión", "Estado", "Motivo",
                  "Copia actual (ruta en el Mac)", "Formato", "Clasificación", "Bitrate (kbps)",
                  "Archivo en la playlist"]

STATE_LABELS = {"optimal": "Óptima", "low_quality": "Baja calidad", "not_found": "No encontrada",
                "pending": "Pendiente"}


# --- Rutas de Traktor --------------------------------------------------------------

def traktor_location(host_path: str, boot_volume: str = DEFAULT_BOOT_VOLUME) -> tuple[str, str, str]:
    """(volumen, DIR, FILE) de una ruta del Mac, con el formato de Traktor.

    `/Volumes/TRAKTOR_NVME/Musica/a.flac` → ("TRAKTOR_NVME", "/:Musica/:", "a.flac").
    Cualquier otra ruta está en el disco de arranque.
    """
    path = PurePosixPath(host_path)
    parts = path.parts[1:-1]          # sin la "/" inicial ni el archivo
    if len(path.parts) > 3 and path.parts[1] == "Volumes":
        volume, folders = parts[1], parts[2:]
    else:
        volume, folders = boot_volume, parts
    directory = "".join(f"/:{folder}" for folder in folders) + "/:"
    return volume, directory, path.name


def traktor_key(host_path: str, boot_volume: str = DEFAULT_BOOT_VOLUME) -> str:
    """Clave de la pista en las playlists: volumen + DIR + archivo."""
    volume, directory, file_name = traktor_location(host_path, boot_volume)
    return f"{volume}{directory}{file_name}"


# --- Playlists -------------------------------------------------------------------

def to_nml(playlist_name: str, tracks: list[PlaylistTrack], boot_volume: str = DEFAULT_BOOT_VOLUME) -> bytes:
    root = ElementTree.Element("NML", VERSION="20")
    ElementTree.SubElement(root, "HEAD", COMPANY="www.native-instruments.com", PROGRAM="Traktor Pro 4")

    # Una pista puede repetirse en la lista, pero en la colección va una vez
    unique = list({track.host_path: track for track in tracks}.values())
    collection = ElementTree.SubElement(root, "COLLECTION", ENTRIES=str(len(unique)))
    for track in unique:
        entry = ElementTree.SubElement(collection, "ENTRY", TITLE=track.title, ARTIST=track.artist)
        volume, directory, file_name = traktor_location(track.host_path, boot_volume)
        ElementTree.SubElement(entry, "LOCATION", DIR=directory, FILE=file_name, VOLUME=volume, VOLUMEID=volume)

    playlists = ElementTree.SubElement(root, "PLAYLISTS")
    folder = ElementTree.SubElement(playlists, "NODE", TYPE="FOLDER", NAME="$ROOT")
    subnodes = ElementTree.SubElement(folder, "SUBNODES", COUNT="1")
    node = ElementTree.SubElement(subnodes, "NODE", TYPE="PLAYLIST", NAME=playlist_name)
    playlist = ElementTree.SubElement(node, "PLAYLIST", ENTRIES=str(len(tracks)), TYPE="LIST",
                                      UUID=uuid.uuid4().hex)
    for track in tracks:
        item = ElementTree.SubElement(playlist, "ENTRY")
        ElementTree.SubElement(item, "PRIMARYKEY", TYPE="TRACK", KEY=traktor_key(track.host_path, boot_volume))

    ElementTree.indent(root, space="")
    return ElementTree.tostring(root, encoding="UTF-8", xml_declaration=True)


def to_m3u8(tracks: list[PlaylistTrack]) -> bytes:
    lines = ["#EXTM3U"]
    for track in tracks:
        seconds = round(track.duration) if track.duration else -1
        label = f"{track.artist} - {track.title}" if track.artist else track.title
        lines.append(f"#EXTINF:{seconds},{label}")
        lines.append(track.host_path)
    return ("\n".join(lines) + "\n").encode("utf-8")


def safe_file_name(name: str, fallback: str = "lista") -> str:
    """Nombre de lista apto como nombre de archivo en macOS y Windows."""
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip(" .")
    return cleaned[:120] or fallback


def to_zip(files: Iterable[tuple[str, bytes]]) -> bytes:
    """Un .zip con los archivos dados; los nombres repetidos se numeran."""
    output = io.BytesIO()
    used: set[str] = set()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files:
            stem, suffix = PurePosixPath(name).stem, PurePosixPath(name).suffix
            unique, number = name, 2
            while unique in used:
                unique, number = f"{stem} ({number}){suffix}", number + 1
            used.add(unique)
            archive.writestr(unique, data)
    return output.getvalue()


# --- Listado de canciones por mejorar ----------------------------------------------

def _report_values(row: ReportRow) -> list:
    return [row.list_name, row.position, row.artist, row.title, row.version,
            STATE_LABELS.get(row.state, row.state), row.reason, row.host_path, row.format.lstrip(".").upper(),
            row.classification, row.bitrate_kbps, row.source_path]


def report_to_csv(rows: Iterable[ReportRow]) -> bytes:
    """CSV con `;` y BOM, que Excel en español abre bien con doble clic."""
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(REPORT_HEADERS)
    for row in rows:
        writer.writerow(["" if value is None else value for value in _report_values(row)])
    return output.getvalue().encode("utf-8-sig")


def report_to_xlsx(rows: Iterable[ReportRow]) -> bytes:
    # openpyxl solo está en las dependencias web
    from openpyxl import Workbook
    from openpyxl.styles import Font

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Por mejorar"
    sheet.append(REPORT_HEADERS)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for row in rows:
        sheet.append(_report_values(row))
    sheet.auto_filter.ref = sheet.dimensions
    sheet.freeze_panes = "A2"

    for column in sheet.columns:
        width = max(len(str(cell.value or "")) for cell in column)
        sheet.column_dimensions[column[0].column_letter].width = min(max(width + 2, 8), 60)

    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()
