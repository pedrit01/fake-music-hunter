"""Indexado de carpetas y obra de búsqueda de listas."""

import asyncio
import os
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from src.web.jobs import JobManager
from src.web.store import SOURCE_TRACKLIST, JobStore
from src.web.tracklist_jobs import SearchFolder, empty_search_counts, index_folder, make_search_work
from src.web.tracklist_store import TracklistStore
from tests.web.fakes import quick_analyze


class TagReader:
    """Etiquetas simuladas que cuentan qué archivos se han leído."""

    def __init__(self, tags=None):
        self.tags = tags or {}
        self.read = []

    def __call__(self, path):
        self.read.append(path.name)
        return self.tags.get(path.name, ("", ""))


class CountingAnalyze:
    def __init__(self, delay_event=None):
        self.analyzed = []
        self._lock = threading.Lock()
        self._delay_event = delay_event

    def __call__(self, path, display_path=None):
        with self._lock:
            self.analyzed.append(os.path.basename(display_path))
        if self._delay_event is not None:
            self._delay_event.wait(5)
        return quick_analyze(path, display_path)


@pytest.fixture
def stores(tmp_path):
    store = JobStore(tmp_path / "fmh.sqlite3")
    yield store, TracklistStore(store)
    store.close()


@pytest.fixture
def music(tmp_path):
    """Carpeta montada en /host/Volumes/Disco/Musica."""
    root = tmp_path / "host" / "Volumes" / "Disco" / "Musica"
    (root / "Angerfist").mkdir(parents=True)
    (root / ".Trash").mkdir()
    (root / "Angerfist" / "Angerfist - Dominator.flac").write_bytes(b"flac")
    (root / "Angerfist" / "Angerfist - Dominator (fake).wav").write_bytes(b"wav")
    (root / "Angerfist" / "Angerfist - Pennywise.mp3").write_bytes(b"mp3")
    (root / "Angerfist" / "portada.jpg").write_bytes(b"jpg")
    (root / "Angerfist" / "Angerfist - Raise Your Fist.m4a").write_bytes(b"m4a")
    (root / ".Trash" / "Angerfist - Dominator.flac").write_bytes(b"flac")
    (root / "enlace.flac").symlink_to(root / "Angerfist" / "Angerfist - Dominator.flac")
    return root


@pytest.fixture
def folder(music):
    return SearchFolder("disco", "/Volumes/Disco/Musica", music)


def test_index_skips_hidden_links_and_other_formats(stores, folder):
    _, tracklists = stores

    rows = index_folder(tracklists, folder, TagReader())

    assert sorted(row.host_path for row in rows) == [
        "/Volumes/Disco/Musica/Angerfist/Angerfist - Dominator (fake).wav",
        "/Volumes/Disco/Musica/Angerfist/Angerfist - Dominator.flac",
        "/Volumes/Disco/Musica/Angerfist/Angerfist - Pennywise.mp3",
    ]


def test_second_index_reads_tags_only_of_new_or_changed_files(stores, folder, music):
    _, tracklists = stores
    first = TagReader({"Angerfist - Pennywise.mp3": ("Angerfist", "Pennywise")})
    index_folder(tracklists, folder, first)
    assert len(first.read) == 3

    second = TagReader()
    rows = index_folder(tracklists, folder, second)
    assert second.read == []
    assert {row.tag_title for row in rows} == {"", "Pennywise"}

    changed = music / "Angerfist" / "Angerfist - Pennywise.mp3"
    changed.write_bytes(b"otro contenido mas largo")
    third = TagReader()
    index_folder(tracklists, folder, third)
    assert third.read == ["Angerfist - Pennywise.mp3"]


def test_deleted_file_leaves_index_and_cache(stores, folder, music):
    _, tracklists = stores
    index_folder(tracklists, folder, TagReader())
    gone = "/Volumes/Disco/Musica/Angerfist/Angerfist - Pennywise.mp3"
    tracklists.save_analysis(gone, (3, 1), {"classification": "legitimate"})

    (music / "Angerfist" / "Angerfist - Pennywise.mp3").unlink()
    index_folder(tracklists, folder, TagReader())

    assert gone not in tracklists.index_rows(folder.host_path)
    assert tracklists.cached_analyses([gone]) == {}


# --- Obra de búsqueda -----------------------------------------------------------

def create_search(store, tracklists, tracks):
    job = store.create_job(SOURCE_TRACKLIST, {"lists": ["Lista"]}, counts=empty_search_counts())
    tracklists.save_tracklist(job["id"], 0, "Lista", "lista.xlsx", "Hoja1", {"title": 1}, 0, tracks)
    return job["id"]


def run_search(store, tracklists, folders, analyze, tracks, cancel_after_first=False, release=None):
    """Ejecuta una búsqueda completa con un JobManager real y un pool de hilos."""
    job_id = create_search(store, tracklists, tracks)

    async def main():
        with ThreadPoolExecutor(max_workers=1) as executor:
            manager = JobManager(store, executor, max_in_flight=1, analyze=analyze)
            manager.start_work(job_id, make_search_work(tracklists, folders, TagReader()))
            if cancel_after_first:
                while not analyze.analyzed:
                    await asyncio.sleep(0.01)
                manager.cancel(job_id)
                release.set()
            while manager.is_active(job_id):
                await asyncio.sleep(0.01)

    asyncio.run(main())
    return job_id


TRACKS = [
    {"position": 1, "artist": "Angerfist", "title": "Dominator", "version": ""},
    {"position": 2, "artist": "Angerfist", "title": "Pennywise", "version": ""},
    {"position": 3, "artist": "Angerfist", "title": "The Depths of Despair", "version": ""},
]


def states(tracklists, job_id):
    tracks, _ = tracklists.list_tracks(job_id)
    return {track["position"]: (track["state"], track["chosen_path"] and os.path.basename(track["chosen_path"]))
            for track in tracks}


def test_search_chooses_the_best_copy_and_counts(stores, folder):
    store, tracklists = stores
    analyze = CountingAnalyze()

    job_id = run_search(store, tracklists, [folder], analyze, TRACKS)

    job = store.get_job(job_id)
    assert job["status"] == "completed"
    assert job["phase"] is None
    assert states(tracklists, job_id) == {
        1: ("optimal", "Angerfist - Dominator.flac"),   # la WAV es fake
        2: ("optimal", "Angerfist - Pennywise.mp3"),     # MP3 legítimo a 320 kbps
        3: ("not_found", None),
    }
    assert job["counts"] == {"optimal": 2, "low_quality": 0, "not_found": 1, "pending": 0, "review": 0}
    assert (job["total"], job["processed"]) == (3, 3)
    assert sorted(analyze.analyzed) == ["Angerfist - Dominator (fake).wav", "Angerfist - Dominator.flac",
                                        "Angerfist - Pennywise.mp3"]


def test_second_search_uses_the_cache_and_replaced_files_are_analyzed_again(stores, folder, music):
    store, tracklists = stores
    run_search(store, tracklists, [folder], CountingAnalyze(), TRACKS)

    again = CountingAnalyze()
    job_id = run_search(store, tracklists, [folder], again, TRACKS)
    assert again.analyzed == []
    assert store.get_job(job_id)["total"] == 0
    assert states(tracklists, job_id)[1] == ("optimal", "Angerfist - Dominator.flac")

    (music / "Angerfist" / "Angerfist - Pennywise.mp3").write_bytes(b"nueva copia, mas grande")
    replaced = CountingAnalyze()
    run_search(store, tracklists, [folder], replaced, TRACKS)
    assert replaced.analyzed == ["Angerfist - Pennywise.mp3"]


def test_cancelled_search_leaves_unanalyzed_tracks_pending(stores, folder):
    store, tracklists = stores
    release = threading.Event()
    analyze = CountingAnalyze(delay_event=release)

    job_id = run_search(store, tracklists, [folder], analyze, TRACKS, cancel_after_first=True, release=release)

    job = store.get_job(job_id)
    assert job["status"] == "cancelled"
    assert len(analyze.analyzed) == 1
    found = states(tracklists, job_id)
    assert found[3] == ("not_found", None)
    assert job["counts"]["pending"] >= 1
    assert sum(job["counts"][state] for state in ("optimal", "low_quality", "not_found", "pending")) == 3


def test_manual_choice_is_respected(stores, folder):
    store, tracklists = stores
    fake_wav = "/Volumes/Disco/Musica/Angerfist/Angerfist - Dominator (fake).wav"
    tracks = [dict(TRACKS[0], manual_choice=fake_wav)]

    job_id = run_search(store, tracklists, [folder], CountingAnalyze(), tracks)

    assert states(tracklists, job_id)[1] == ("low_quality", "Angerfist - Dominator (fake).wav")


def test_cancelling_while_reviewing_a_playlist_does_not_search_other_copies(stores, folder):
    store, tracklists = stores
    release = threading.Event()
    analyze = CountingAnalyze(delay_event=release)
    music = "/Volumes/Disco/Musica/Angerfist"
    tracks = [dict(TRACKS[0], source_path=f"{music}/Angerfist - Dominator (fake).wav"),
              dict(TRACKS[1], source_path=f"{music}/Angerfist - Pennywise.mp3")]

    job_id = run_search(store, tracklists, [folder], analyze, tracks, cancel_after_first=True, release=release)

    assert store.get_job(job_id)["status"] == "cancelled"
    assert analyze.analyzed == ["Angerfist - Dominator (fake).wav"]
    assert {state for state, _ in states(tracklists, job_id).values()} == {"pending"}
