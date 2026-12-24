"""Lectura de playlists de Traktor y M3U."""

import pytest

from src.tracklists.exporters import PlaylistTrack, to_m3u8, to_nml, traktor_key
from src.tracklists.playlists import (ORIGINAL_TITLE, names_from_path, path_from_traktor_key, read_playlists)
from src.tracklists.reader import KIND_PLAYLIST, TracklistError

NVME = "/Volumes/TRAKTOR_NVME/Musica"

COLLECTION = """<?xml version="1.0" encoding="UTF-8" standalone="no" ?>
<NML VERSION="20"><HEAD COMPANY="www.native-instruments.com" PROGRAM="Traktor Pro 4"></HEAD>
<COLLECTION ENTRIES="2">
<ENTRY TITLE="Dominator (Outblast &amp; Angerfist Remix)" ARTIST="Human Resource"><LOCATION DIR="/:Musica/:" FILE="a.flac" VOLUME="TRAKTOR_NVME" VOLUMEID="TRAKTOR_NVME"></LOCATION><CUE_V2 NAME="n.n."></CUE_V2></ENTRY>
<ENTRY TITLE="Grabación"><LOCATION DIR="/:Users/:dj/:" FILE="b.wav" VOLUME="C/:" VOLUMEID="x"></LOCATION></ENTRY>
</COLLECTION>
<PLAYLISTS><NODE TYPE="FOLDER" NAME="$ROOT"><SUBNODES COUNT="5">
<NODE TYPE="SMARTLIST" NAME="Top"><SMARTLIST UUID="1"><SEARCH_EXPRESSION QUERY="x"></SEARCH_EXPRESSION></SMARTLIST></NODE>
<NODE TYPE="PLAYLIST" NAME="Vacía"><PLAYLIST ENTRIES="0" TYPE="LIST"></PLAYLIST></NODE>
<NODE TYPE="PLAYLIST" NAME="Hard"><PLAYLIST ENTRIES="3" TYPE="LIST">
<ENTRY><PRIMARYKEY TYPE="TRACK" KEY="C/:/:Users/:dj/:b.wav"></PRIMARYKEY></ENTRY>
<ENTRY><PRIMARYKEY TYPE="TRACK" KEY="TRAKTOR_NVME/:Musica/:a.flac"></PRIMARYKEY></ENTRY>
<ENTRY><PRIMARYKEY TYPE="TRACK" KEY="TRAKTOR_NVME/:Musica/:Polaris - Another World.wav"></PRIMARYKEY></ENTRY>
</PLAYLIST></NODE>
<NODE TYPE="FOLDER" NAME="2025"><SUBNODES COUNT="1"><NODE TYPE="PLAYLIST" NAME="Hard"><PLAYLIST ENTRIES="1" TYPE="LIST">
<ENTRY><PRIMARYKEY TYPE="TRACK" KEY="Macintosh HD/:Users/:ana/:c.mp3"></PRIMARYKEY></ENTRY></PLAYLIST></NODE></SUBNODES></NODE>
<NODE TYPE="PLAYLIST" NAME="Hard"><PLAYLIST ENTRIES="1" TYPE="LIST">
<ENTRY><PRIMARYKEY TYPE="TRACK" KEY="TRAKTOR_NVME/:Musica/:a.flac"></PRIMARYKEY></ENTRY></PLAYLIST></NODE>
</SUBNODES></NODE></PLAYLISTS></NML>""".encode()


def test_collection_gives_its_playlists_with_songs():
    playlists = read_playlists("collection.nml", COLLECTION)

    assert [(p.sheet_name, p.name, len(p.tracks)) for p in playlists] == [
        ("Hard", "Hard", 3), ("2025/Hard", "Hard", 1), ("Hard (2)", "Hard", 1)]
    assert all(p.kind == KIND_PLAYLIST for p in playlists)
    recording, dominator, polaris = playlists[0].tracks
    assert (recording.title, recording.source_path) == ("Grabación", "C:/Users/dj/b.wav")
    assert (dominator.artist, dominator.title, dominator.version, dominator.source_path) == (
        "Human Resource", "Dominator", "Outblast & Angerfist Remix", f"{NVME}/a.flac")
    # No está en la colección: los nombres salen del archivo
    assert (polaris.position, polaris.artist, polaris.title) == (3, "Polaris", "Another World")


@pytest.mark.parametrize("path", [
    f"{NVME}/Angerfist & Outblast/L’amour – Raúl.flac", "/Users/ana/Música/100% [x].wav"])
def test_traktor_key_round_trip(path):
    assert path_from_traktor_key(traktor_key(path, "Macintosh HD"), "Macintosh HD") == path


def test_own_exports_can_be_read_back():
    tracks = [PlaylistTrack(f"{NVME}/a.flac", "Raúl Soto & Miguel Serna", "Rising"),
              PlaylistTrack(f"{NVME}/b.wav", "Polaris", "Another World (X Remix)", 200)]

    [nml] = read_playlists("lista.nml", to_nml("Nostalgic", tracks))
    [m3u] = read_playlists("lista.m3u8", to_m3u8(tracks))

    assert (nml.name, m3u.name) == ("Nostalgic", "lista")
    assert nml.tracks == m3u.tracks
    assert (nml.tracks[1].title, nml.tracks[1].version) == ("Another World", "X Remix")


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
def test_release_m3u_without_extinf(encoding):
    text = "01_vortex_-_its_ecstasy.flac\r\n\r\n02_raúl_-_canción_(remix).flac\r\nhttp://radio/x.mp3\r\n"

    [playlist] = read_playlists("00_vortex.m3u", text.encode(encoding))

    assert [(t.artist, t.title, t.version, t.source_path) for t in playlist.tracks] == [
        ("vortex", "its ecstasy", "", "01_vortex_-_its_ecstasy.flac"),
        ("raúl", "canción", "remix", "02_raúl_-_canción_(remix).flac")]


def test_m3u_with_windows_and_url_paths():
    text = "#EXTM3U\n#EXTINF:12,A - B\nD:\\Music\\a b.mp3\n#EXTINF:-1,C\nfile:///Volumes/X/c%20d.flac\n"

    [playlist] = read_playlists("x.m3u", text.encode())

    assert [t.source_path for t in playlist.tracks] == ["D:/Music/a b.mp3", "/Volumes/X/c d.flac"]


def test_title_that_cannot_be_rebuilt_is_kept():
    [playlist] = read_playlists("x.m3u", b"#EXTINF:1,A - B (X Remix) [HQ]\n/a.mp3\n")

    assert playlist.tracks[0].extra == {ORIGINAL_TITLE: "B (X Remix) [HQ]"}
    assert names_from_path("/x/1999.mp3") == ("", "1999")


@pytest.mark.parametrize("name, data", [
    ("rota.nml", b"<NML><COLLECTION>"),
    ("doctype.nml", b'<!DOCTYPE x [<!ENTITY a "b">]>' + COLLECTION.split(b"?>", 1)[1]),
    ("vacia.nml", b"<NML></NML>"), ("vacia.m3u", b"#EXTM3U\n"), ("binario.m3u", b"\x00\x01")])
def test_invalid_playlists_are_rejected(name, data):
    with pytest.raises(TracklistError, match=name):
        read_playlists(name, data)
