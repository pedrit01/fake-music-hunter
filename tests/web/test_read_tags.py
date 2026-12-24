"""Lectura de etiquetas de los archivos indexados, en especial de los WAV."""

import sqlite3
import struct
import wave

from mutagen.id3 import TIT2, TPE1
from mutagen.wave import WAVE

from src.tracklists.matching import FileMatcher, IndexedFile
from src.web.store import JobStore
from src.web.tracklist_jobs import TAGS_VERSION, SearchFolder, index_folder, read_tags
from src.web.tracklist_store import IndexRow, TracklistStore


def write_silent_wav(path):
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(44100)
        output.writeframes(b"\0\0" * 100)


def riff_info_chunk(fields: dict[bytes, bytes]) -> bytes:
    body = b"INFO"
    for field_id, text in fields.items():
        data = text + b"\0"
        body += field_id + struct.pack("<I", len(data)) + data + (b"\0" if len(data) % 2 else b"")
    return b"LIST" + struct.pack("<I", len(body)) + body


def append_chunk(path, chunk: bytes) -> None:
    """Añade un bloque al final del WAV y corrige el tamaño de la cabecera RIFF."""
    data = bytearray(path.read_bytes()) + chunk
    data[4:8] = struct.pack("<I", len(data) - 8)
    path.write_bytes(bytes(data))


def test_wav_with_riff_info_gives_artist_and_title(tmp_path):
    path = tmp_path / "A.wav"
    write_silent_wav(path)
    append_chunk(path, riff_info_chunk({b"ITRK": b"1", b"INAM": b"Oh Shit", b"IART": b"Javi Boss"}))

    assert read_tags(path) == ("Javi Boss", "Oh Shit")


def test_riff_info_in_latin1_is_decoded(tmp_path):
    path = tmp_path / "B1.wav"
    write_silent_wav(path)
    append_chunk(path, riff_info_chunk({b"IART": "Jorge León".encode("latin-1"), b"INAM": b"Complicated"}))

    assert read_tags(path) == ("Jorge León", "Complicated")


def test_wav_with_id3_gives_artist_and_title(tmp_path):
    path = tmp_path / "B2.wav"
    write_silent_wav(path)
    audio = WAVE(str(path))
    audio.add_tags()
    audio.tags.add(TPE1(encoding=3, text=["Angerfist"]))
    audio.tags.add(TIT2(encoding=3, text=["Dominator"]))
    audio.save()

    assert read_tags(path) == ("Angerfist", "Dominator")


def test_wav_without_tags_and_broken_files_give_nothing(tmp_path):
    plain = tmp_path / "plain.wav"
    write_silent_wav(plain)
    broken = tmp_path / "broken.wav"
    broken.write_bytes(b"RIFF\x10\x00\x00\x00WAVELIST\x02\x00\x00\x00ab")

    assert read_tags(plain) == ("", "")
    assert read_tags(broken) == ("", "")


def test_file_named_only_by_side_is_found_by_its_tags(tmp_path):
    path = tmp_path / "A.wav"
    write_silent_wav(path)
    append_chunk(path, riff_info_chunk({b"INAM": b"Oh Shit", b"IART": b"Javi Boss"}))
    artist, title = read_tags(path)

    matcher = FileMatcher([IndexedFile("/Volumes/Disco/A.wav", artist, title)])
    match = matcher.match("Javi Boss", "Oh Shit")

    assert [candidate.host_path for candidate in match.accepted] == ["/Volumes/Disco/A.wav"]


def test_rows_indexed_with_an_older_tag_reader_are_read_again(tmp_path):
    store = JobStore(tmp_path / "fmh.sqlite3")
    tracklists = TracklistStore(store)
    root = tmp_path / "Musica"
    root.mkdir()
    path = root / "A.wav"
    write_silent_wav(path)
    append_chunk(path, riff_info_chunk({b"INAM": b"Oh Shit", b"IART": b"Javi Boss"}))
    stat = path.stat()
    # Así quedó indexado por la versión anterior: sin etiquetas
    tracklists.save_index_rows([IndexRow("/Volumes/Disco/Musica/A.wav", stat.st_size, stat.st_mtime_ns)])

    rows = index_folder(tracklists, SearchFolder("disco", "/Volumes/Disco/Musica", root))

    assert rows == [IndexRow("/Volumes/Disco/Musica/A.wav", stat.st_size, stat.st_mtime_ns,
                             "Javi Boss", "Oh Shit", TAGS_VERSION)]
    assert tracklists.index_rows("/Volumes/Disco/Musica")["/Volumes/Disco/Musica/A.wav"].tags_version == TAGS_VERSION
    store.close()


def test_old_database_gets_the_tags_version_column(tmp_path):
    database = tmp_path / "fmh.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("CREATE TABLE file_index (host_path TEXT PRIMARY KEY, size INTEGER NOT NULL, "
                       "mtime_ns INTEGER NOT NULL, tag_artist TEXT NOT NULL DEFAULT '', "
                       "tag_title TEXT NOT NULL DEFAULT '', indexed_at TEXT NOT NULL)")
    connection.execute("INSERT INTO file_index VALUES ('/V/a.wav', 1, 2, '', '', 'ayer')")
    connection.commit()
    connection.close()

    store = JobStore(database)
    tracklists = TracklistStore(store)

    assert tracklists.index_rows("/V")["/V/a.wav"].tags_version == 0
    store.close()
