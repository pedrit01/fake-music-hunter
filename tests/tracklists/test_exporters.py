"""Playlists NML y M3U8, y listado de canciones por mejorar."""

import csv
import io
import xml.etree.ElementTree as ElementTree
import zipfile

from openpyxl import load_workbook

from src.tracklists.exporters import (REPORT_HEADERS, PlaylistTrack, ReportRow, report_to_csv, report_to_xlsx,
                                      safe_file_name, to_m3u8, to_nml, to_zip, traktor_key, traktor_location)

NVME = "/Volumes/TRAKTOR_NVME/Musica/Angerfist/Outblast, Angerfist, Tha Watcher/" \
       "Human Resource - Dominator (Outblast & Angerfist Remix) (Act of Rage Edit).flac"
HOME = "/Users/pedro/Soulseek Downloads/MUSICA/Bliss - Big Game.wav"
SPECIAL = "/Volumes/TRAKTOR_NVME/Musica/Xavireg/When You’re Gone \"Vívela\".mp3"


def test_external_disk_location_matches_traktor():
    # Mismo DIR, FILE y VOLUME que en el collection.nml de Traktor 4.5.1
    assert traktor_location(NVME) == (
        "TRAKTOR_NVME", "/:Musica/:Angerfist/:Outblast, Angerfist, Tha Watcher/:",
        "Human Resource - Dominator (Outblast & Angerfist Remix) (Act of Rage Edit).flac")
    assert traktor_key("/Volumes/TRAKTOR_NVME/Musica/Evil Activities/Make a Wish/01 - Make a Wish.flac") == \
        "TRAKTOR_NVME/:Musica/:Evil Activities/:Make a Wish/:01 - Make a Wish.flac"


def test_user_folder_is_on_the_boot_disk():
    assert traktor_location(HOME, "Macintosh HD") == (
        "Macintosh HD", "/:Users/:pedro/:Soulseek Downloads/:MUSICA/:", "Bliss - Big Game.wav")
    assert traktor_location("/Volumes/Disco/a.flac") == ("Disco", "/:", "a.flac")


def test_nml_structure_and_escaping():
    tracks = [PlaylistTrack(NVME, "Human Resource", "Dominator (Outblast & Angerfist Remix)", 312.4),
              PlaylistTrack(SPECIAL, "Xavireg", "When You’re Gone \"Vívela\""),
              PlaylistTrack(HOME, "Bliss", "Big Game")]

    root = ElementTree.fromstring(to_nml("Hardcore & más", tracks, boot_volume="Macintosh HD"))

    assert (root.tag, root.get("VERSION")) == ("NML", "20")
    entries = root.findall("COLLECTION/ENTRY")
    assert root.find("COLLECTION").get("ENTRIES") == "3"
    assert entries[1].get("TITLE") == "When You’re Gone \"Vívela\""
    location = entries[0].find("LOCATION")
    assert (location.get("VOLUME"), location.get("VOLUMEID")) == ("TRAKTOR_NVME", "TRAKTOR_NVME")

    folder = root.find("PLAYLISTS/NODE")
    assert (folder.get("TYPE"), folder.get("NAME")) == ("FOLDER", "$ROOT")
    node = folder.find("SUBNODES/NODE")
    assert (node.get("TYPE"), node.get("NAME")) == ("PLAYLIST", "Hardcore & más")
    playlist = node.find("PLAYLIST")
    assert (playlist.get("TYPE"), playlist.get("ENTRIES")) == ("LIST", "3")
    assert len(playlist.get("UUID")) == 32
    keys = [key.get("KEY") for key in playlist.findall("ENTRY/PRIMARYKEY")]
    assert keys == [traktor_key(NVME), traktor_key(SPECIAL), traktor_key(HOME, "Macintosh HD")]
    # Cada clave de la playlist corresponde a una pista de la colección
    collection_keys = {e.find("LOCATION").get("VOLUME") + e.find("LOCATION").get("DIR") + e.find("LOCATION").get("FILE")
                       for e in entries}
    assert set(keys) == collection_keys


def test_empty_nml_is_valid():
    root = ElementTree.fromstring(to_nml("Vacía", []))

    assert root.find("PLAYLISTS/NODE/SUBNODES/NODE/PLAYLIST").get("ENTRIES") == "0"


def test_m3u8():
    text = to_m3u8([PlaylistTrack(NVME, "Human Resource", "Dominator", 312.4),
                    PlaylistTrack(HOME, "", "Big Game")]).decode("utf-8")

    assert text.splitlines() == ["#EXTM3U", "#EXTINF:312,Human Resource - Dominator", NVME,
                                 "#EXTINF:-1,Big Game", HOME]


def test_zip_with_one_file_per_list_and_repeated_names():
    data = to_zip([("Hardcore.nml", b"a"), ("Cantaditas.nml", b"b"), ("Hardcore.nml", b"c")])

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert archive.namelist() == ["Hardcore.nml", "Cantaditas.nml", "Hardcore (2).nml"]


def test_safe_file_name():
    assert safe_file_name("Central y Masía / 2007: lo mejor?") == "Central y Masía _ 2007_ lo mejor_"
    assert safe_file_name("...") == "lista"


ROWS = [
    ReportRow("Hardcore", 4, "Tha Playah", "Mastah of Shock", "Angerfist Remix", "low_quality", "Solo copias fake",
              "/Volumes/D/Musica/Mastah.flac", ".flac", "fake", 1411),
    ReportRow("Hardcore", 7, "DJ D", "D-Power", "", "not_found", "No encontrada"),
    ReportRow("Cantaditas", 2, "Dasha", "My Way", "DJ Juanma Remix", "low_quality", "MP3 de 192 kbps",
              "/Users/ana/My Way.mp3", ".mp3", "legitimate", 192),
]


def test_report_csv():
    data = report_to_csv(ROWS)

    assert data.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";"))
    assert rows[0] == REPORT_HEADERS
    assert [row[6] for row in rows[1:]] == ["Solo copias fake", "No encontrada", "MP3 de 192 kbps"]
    assert rows[1][5] == "Baja calidad" and rows[2][5] == "No encontrada"
    assert rows[3][8:] == ["MP3", "legitimate", "192", ""]


def test_report_xlsx():
    workbook = load_workbook(io.BytesIO(report_to_xlsx(ROWS)))
    sheet = workbook.active

    rows = list(sheet.iter_rows(values_only=True))
    assert list(rows[0]) == REPORT_HEADERS
    assert len(rows) == 4
    assert [(row[0], row[1], row[6]) for row in rows[1:]] == [
        ("Hardcore", 4, "Solo copias fake"), ("Hardcore", 7, "No encontrada"), ("Cantaditas", 2, "MP3 de 192 kbps")]
    assert sheet.auto_filter.ref == "A1:L4"
    assert sheet["A1"].font.bold
