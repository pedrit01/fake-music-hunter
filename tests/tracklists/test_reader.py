"""Lectura de listas XLSX y CSV."""

import pytest

from src.tracklists.reader import (MAX_FILE_BYTES, ColumnMapping, TracklistError, build_tracklist,
                                   read_sheets, read_tracklists)
from tests.tracklists.helpers import HARDCORE_ROWS, JARKO_ROWS, csv_bytes, xlsx_bytes


def test_hardcore_format_header_on_second_row():
    [tracklist] = read_tracklists("Hardcore-Internacional.xlsx", xlsx_bytes({"Hardcore internacional": HARDCORE_ROWS}))

    assert tracklist.name == "Hardcore internacional"
    assert tracklist.mapping == ColumnMapping(title=2, artist=1, version=3, header_row=1)
    assert [(t.position, t.artist, t.title, t.version) for t in tracklist.tracks] == [
        (1, "The Stunned Guys", "Raise Cain", ""),
        (2, "Tha Playah", "Mastah of Shock", "Angerfist Remix"),
        (3, "Tha Playah & DJ Mad Dog", "Enter the Time Machine", "DJ Mad Dog Mix"),
    ]
    assert tracklist.tracks[0].extra == {"N.º": "1"}


def test_title_with_version_and_extra_columns():
    [tracklist] = read_tracklists("Jarko.xlsx", xlsx_bytes({"112 temas": JARKO_ROWS}))

    assert tracklist.name == "Central y Masía"
    assert tracklist.mapping.title_has_version
    assert tracklist.mapping.version is None
    heroes = tracklist.tracks[1]
    assert (heroes.artist, heroes.title, heroes.version) == ("Bossma 7", "Heroes", "DJ Juanma Remix")
    assert heroes.extra == {"N.º": "6", "Selección": "Jarko / hardcore nacional", "Año de la edición": "2009",
                            "Disco de referencia": "Print the Melody", "Fuente": "Consultar edición"}


def test_workbook_with_two_sheets_ignores_the_one_without_header():
    data = xlsx_bytes({"Temas": HARDCORE_ROWS, "Notas": [["Revisar antes del sábado"], ["Llevar pendrive"]]})

    temas, notas = read_tracklists("libro.xlsx", data)

    assert len(temas.tracks) == 3
    assert notas.tracks == [] and notas.mapping is None
    assert "cabecera" in notas.warning
    assert notas.columns == ["Columna A"]


def test_empty_rows_and_rows_without_title_are_ignored():
    rows = HARDCORE_ROWS + [[None, None, None, None], [None, None, None, None], [None, None, None, None],
                            ["Total", None, None, None], [4, "DJ D", "D-Power", None]]

    [tracklist] = read_tracklists("lista.xlsx", xlsx_bytes({"Hoja1": rows}))

    assert len(tracklist.tracks) == 4
    assert tracklist.ignored_rows == 4
    assert tracklist.tracks[-1].position == 4


def test_trailing_empty_rows_are_not_counted():
    rows = HARDCORE_ROWS + [[None, None, None, None]] * 5

    [tracklist] = read_tracklists("lista.xlsx", xlsx_bytes({"Hoja1": rows}))

    assert tracklist.ignored_rows == 0


def test_csv_from_spanish_excel_with_semicolons_and_cp1252():
    rows = [["Artista", "Tema", "Versión"], ["Versus IV", "Vívela", ""], ["Dasha", "My Way", "DJ Juanma Remix"]]

    [tracklist] = read_tracklists("Cantaditas.csv", csv_bytes(rows, delimiter=";", encoding="cp1252"))

    assert tracklist.sheet_name is None
    assert tracklist.name == "Cantaditas"
    assert [(t.artist, t.title, t.version) for t in tracklist.tracks] == [
        ("Versus IV", "Vívela", ""), ("Dasha", "My Way", "DJ Juanma Remix")]


def test_csv_with_commas_and_utf8_bom():
    data = "\ufeffArtist,Title\nPolaris,Another World\n".encode("utf-8")

    [tracklist] = read_tracklists("lista.csv", data)

    assert [(t.artist, t.title) for t in tracklist.tracks] == [("Polaris", "Another World")]


def test_typographic_apostrophe_is_kept_in_the_title():
    rows = [["Artista", "Tema"], ["Xavireg Vol. 4", "When You’re Gone"]]

    [tracklist] = read_tracklists("lista.csv", csv_bytes(rows))

    assert tracklist.tracks[0].title == "When You’re Gone"


def test_manual_mapping_replaces_the_detected_one():
    rows = [["Artista", "Tema", "Notas"], ["Polaris", "pendiente", "Another World"]]
    [sheet] = read_sheets("lista.csv", csv_bytes(rows))

    detected = build_tracklist(sheet)
    chosen = build_tracklist(sheet, ColumnMapping(title=2, artist=0, header_row=0))

    assert detected.tracks[0].title == "pendiente"
    assert chosen.tracks[0].title == "Another World"
    assert chosen.tracks[0].extra == {"Tema": "pendiente"}


def test_manual_mapping_for_a_sheet_without_header():
    rows = [["Polaris", "Another World"], ["Dasha", "My Way"]]
    [sheet] = read_sheets("sin-cabecera.csv", csv_bytes(rows))

    tracklist = build_tracklist(sheet, ColumnMapping(title=1, artist=0, header_row=None))

    assert [(t.artist, t.title) for t in tracklist.tracks] == [("Polaris", "Another World"), ("Dasha", "My Way")]
    assert tracklist.columns == ["Columna A", "Columna B"]


def test_mappings_by_sheet_name():
    data = xlsx_bytes({"Temas": [["Artista", "Tema", "Notas"], ["Polaris", "x", "Another World"]]})

    [tracklist] = read_tracklists("libro.xlsx", data, {"Temas": ColumnMapping(title=2, artist=0, header_row=0)})

    assert tracklist.tracks[0].title == "Another World"


@pytest.mark.parametrize("file_name, data, message", [
    ("lista.pdf", b"%PDF-1.4", "solo se admiten"),
    ("lista.xlsx", b"esto no es un zip", "no es un archivo .xlsx"),
    ("enorme.csv", b"x" * (MAX_FILE_BYTES + 1), "tamaño máximo"),
])
def test_invalid_files_are_rejected_with_the_file_name(file_name, data, message):
    with pytest.raises(TracklistError) as error:
        read_tracklists(file_name, data)

    assert file_name in str(error.value)
    assert message in str(error.value)


def test_too_many_rows_is_rejected(monkeypatch):
    monkeypatch.setattr("src.tracklists.reader.MAX_ROWS", 3)
    rows = [["Artista", "Tema"]] + [["A", f"Tema {n}"] for n in range(20)]

    with pytest.raises(TracklistError, match="más de 3 filas"):
        read_tracklists("larga.csv", csv_bytes(rows))
