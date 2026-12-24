"""
Lectura de listas de canciones desde XLSX y CSV.

Una lista es una hoja (o un CSV) con una fila de cabecera que tiene al menos
una columna de título. La cabecera no tiene por qué estar en la primera fila:
las listas que se preparan a mano suelen empezar con una fila de título
("Hardcore internacional / 200 temas").
"""

import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePath
from typing import Optional

from src.tracklists.normalize import fold, split_title_version

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
MAX_SHEETS = 20

# De dónde sale una lista: una tabla (XLSX, CSV) o una playlist, que ya apunta a archivos
KIND_TABLE = "table"
KIND_PLAYLIST = "playlist"
# Filas en las que se busca la cabecera
HEADER_SEARCH_ROWS = 10

# Nombres de columna reconocidos, ya normalizados con fold()
ARTIST_HEADERS = {"artista", "artistas", "artist", "artists", "interprete", "autor"}
TITLE_HEADERS = {"tema", "titulo", "title", "track", "cancion", "song", "nombre", "track title"}
TITLE_WITH_VERSION_HEADERS = {"tema y version", "titulo y version", "tema version", "track and version",
                              "title and version", "cancion y version"}
VERSION_HEADERS = {"version", "version edicion", "edicion", "mix", "remix", "version mix", "mix version",
                   "version remix"}

# Nombres por defecto de las hojas, que no sirven como nombre de la lista
_DEFAULT_SHEET_NAME = re.compile(r"^(?:hoja|sheet|tabla|table)\s*\d*$", re.IGNORECASE)


class TracklistError(ValueError):
    """Un archivo de lista que no se puede leer. El mensaje es para el usuario."""


@dataclass(frozen=True)
class ColumnMapping:
    """Qué columna es cada dato. Los índices empiezan en 0."""

    title: int
    artist: Optional[int] = None
    version: Optional[int] = None
    # La columna de título trae también la versión ("Tema y versión")
    title_has_version: bool = False
    # Fila de la cabecera; None si la hoja no tiene cabecera y los datos empiezan en la primera fila
    header_row: Optional[int] = None


@dataclass
class Sheet:
    """Una hoja o un CSV tal como se ha leído, todavía sin interpretar."""

    file_name: str
    sheet_name: Optional[str]      # None en un CSV
    rows: list[list[str]]


@dataclass
class TrackRow:
    position: int                  # 1, 2, 3… en el orden de la lista
    artist: str
    title: str
    version: str
    extra: dict[str, str] = field(default_factory=dict)
    source_path: Optional[str] = None   # archivo que usa la playlist (ver playlists.py)


@dataclass
class Tracklist:
    file_name: str
    sheet_name: Optional[str]
    name: str
    columns: list[str]             # nombres de columna (o "Columna A"… si no hay cabecera)
    mapping: Optional[ColumnMapping]
    tracks: list[TrackRow]
    ignored_rows: int
    warning: Optional[str] = None  # por qué no se ha podido leer como lista
    kind: str = KIND_TABLE


# --- Lectura de archivos ---------------------------------------------------

def read_sheets(file_name: str, data: bytes) -> list[Sheet]:
    """Lee un .xlsx o un .csv y devuelve sus hojas sin interpretar.

    Raises:
        TracklistError: tipo no admitido, archivo dañado o por encima de los límites.
    """
    if len(data) > MAX_FILE_BYTES:
        raise TracklistError(f"{file_name}: supera el tamaño máximo de {MAX_FILE_BYTES // (1024 * 1024)} MB")
    extension = PurePath(file_name).suffix.lower()
    if extension == ".xlsx":
        return _read_xlsx(file_name, data)
    if extension == ".csv":
        return [_read_csv(file_name, data)]
    raise TracklistError(f"{file_name}: solo se admiten archivos .xlsx y .csv")


def _read_xlsx(file_name: str, data: bytes) -> list[Sheet]:
    # Se importa aquí para que quien solo lea CSV no necesite openpyxl
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except (zipfile.BadZipFile, KeyError, OSError, ValueError) as error:
        raise TracklistError(f"{file_name}: no es un archivo .xlsx válido") from error

    try:
        if len(workbook.sheetnames) > MAX_SHEETS:
            raise TracklistError(f"{file_name}: tiene más de {MAX_SHEETS} hojas")
        sheets = []
        for worksheet in workbook.worksheets:
            rows = []
            for row in worksheet.iter_rows(values_only=True):
                rows.append([_cell_text(value) for value in row])
                if len(rows) > MAX_ROWS + HEADER_SEARCH_ROWS:
                    raise TracklistError(
                        f"{file_name}: la hoja \"{worksheet.title}\" tiene más de {MAX_ROWS} filas")
            sheets.append(Sheet(file_name=file_name, sheet_name=worksheet.title, rows=_trim(rows)))
        return sheets
    finally:
        workbook.close()


def _read_csv(file_name: str, data: bytes) -> Sheet:
    text = decode_text(data)
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
        delimiter = dialect.delimiter
    except csv.Error:
        # Una sola columna, o un formato que el sniffer no entiende
        delimiter = ";" if sample.count(";") > sample.count(",") else ","

    rows = []
    for row in csv.reader(io.StringIO(text), delimiter=delimiter):
        rows.append([cell.strip() for cell in row])
        if len(rows) > MAX_ROWS + HEADER_SEARCH_ROWS:
            raise TracklistError(f"{file_name}: tiene más de {MAX_ROWS} filas")
    return Sheet(file_name=file_name, sheet_name=None, rows=_trim(rows))


def decode_text(data: bytes) -> str:
    """UTF-8 (con o sin BOM) y, si no lo es, la codificación de Excel en Windows."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _trim(rows: list[list[str]]) -> list[list[str]]:
    """Quita las filas vacías del final, que Excel deja a menudo."""
    while rows and not any(rows[-1]):
        rows.pop()
    return rows


# --- Interpretación ----------------------------------------------------------

def detect_mapping(rows: list[list[str]]) -> Optional[ColumnMapping]:
    """Busca la cabecera entre las primeras filas y asigna las columnas por su nombre."""
    for row_index, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
        names = [fold(cell) for cell in row]
        title = _first_index(names, TITLE_WITH_VERSION_HEADERS)
        title_has_version = title is not None
        if title is None:
            title = _first_index(names, TITLE_HEADERS)
        if title is None:
            continue
        return ColumnMapping(
            title=title,
            artist=_first_index(names, ARTIST_HEADERS),
            version=None if title_has_version else _first_index(names, VERSION_HEADERS),
            title_has_version=title_has_version,
            header_row=row_index,
        )
    return None


def build_tracklist(sheet: Sheet, mapping: Optional[ColumnMapping] = None) -> Tracklist:
    """Convierte una hoja en lista, con la asignación indicada o la detectada.

    Si no hay asignación y no se detecta cabecera, la lista queda sin canciones
    y con un aviso, para que el usuario asigne las columnas a mano.
    """
    if mapping is None:
        mapping = detect_mapping(sheet.rows)
    width = max((len(row) for row in sheet.rows), default=0)

    if mapping is None:
        return Tracklist(
            file_name=sheet.file_name, sheet_name=sheet.sheet_name, name=_list_name(sheet, None),
            columns=[_column_letter(index) for index in range(width)], mapping=None, tracks=[],
            ignored_rows=0,
            warning="No se ha encontrado una fila de cabecera con una columna de título",
        )

    if mapping.header_row is None:
        columns = [_column_letter(index) for index in range(width)]
        data_rows = sheet.rows
    else:
        header = sheet.rows[mapping.header_row] if mapping.header_row < len(sheet.rows) else []
        columns = [header[index] if index < len(header) and header[index] else _column_letter(index)
                   for index in range(width)]
        data_rows = sheet.rows[mapping.header_row + 1:]

    if len(data_rows) > MAX_ROWS:
        raise TracklistError(f"{sheet.file_name}: tiene más de {MAX_ROWS} filas")

    tracks: list[TrackRow] = []
    ignored = 0
    mapped = {mapping.title, mapping.artist, mapping.version}
    for row in data_rows:
        title = _get(row, mapping.title)
        if not title:
            ignored += 1
            continue
        version = _get(row, mapping.version)
        if not version:
            # Sin columna de versión (o vacía): la versión va al final del título
            title, version = split_title_version(title)
        extra = {columns[index]: value for index, value in enumerate(row)
                 if index not in mapped and value and index < len(columns)}
        tracks.append(TrackRow(position=len(tracks) + 1, artist=_get(row, mapping.artist),
                               title=title, version=version, extra=extra))

    return Tracklist(file_name=sheet.file_name, sheet_name=sheet.sheet_name, name=_list_name(sheet, mapping),
                     columns=columns, mapping=mapping, tracks=tracks, ignored_rows=ignored)


def read_tracklists(file_name: str, data: bytes,
                    mappings: Optional[dict[Optional[str], ColumnMapping]] = None) -> list[Tracklist]:
    """Lee un archivo y devuelve una lista por hoja.

    Args:
        mappings: asignación elegida por el usuario para cada hoja (por su
            nombre; None en un CSV). Las hojas que no aparecen usan la detectada.
    """
    mappings = mappings or {}
    return [build_tracklist(sheet, mappings.get(sheet.sheet_name)) for sheet in read_sheets(file_name, data)]


def _list_name(sheet: Sheet, mapping: Optional[ColumnMapping]) -> str:
    """Nombre de la lista: la fila de título, si la hay; si no, la hoja o el archivo.

    "Hardcore internacional  /  200 temas" → "Hardcore internacional".
    """
    header_row = mapping.header_row if mapping and mapping.header_row is not None else 0
    for row in sheet.rows[:header_row]:
        texts = [cell for cell in row if cell]
        if len(texts) == 1:
            return texts[0].split(" / ")[0].strip()
    if sheet.sheet_name and not _DEFAULT_SHEET_NAME.match(sheet.sheet_name):
        return sheet.sheet_name
    return PurePath(sheet.file_name).stem


def _first_index(names: list[str], accepted: set[str]) -> Optional[int]:
    for index, name in enumerate(names):
        if name in accepted:
            return index
    return None


def _get(row: list[str], index: Optional[int]) -> str:
    if index is None or index >= len(row):
        return ""
    return row[index].strip()


def _column_letter(index: int) -> str:
    """0 → "Columna A", 26 → "Columna AA"."""
    letters = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(ord("A") + remainder) + letters
    return f"Columna {letters}"
