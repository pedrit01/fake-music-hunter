"""Persistencia de listas, índice de archivos y caché de análisis."""

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from src.web.store import SOURCE_TRACKLIST, JobStore
from src.web.tracklist_store import IndexRow, TracklistStore

# Tabla jobs tal como la creaba la versión 2.2.0, sin la columna phase
OLD_JOBS_TABLE = """
CREATE TABLE jobs (
    id TEXT PRIMARY KEY, source TEXT NOT NULL, params TEXT NOT NULL, status TEXT NOT NULL,
    total INTEGER NOT NULL DEFAULT 0, processed INTEGER NOT NULL DEFAULT 0, counts TEXT NOT NULL,
    error TEXT, created_at TEXT NOT NULL, finished_at TEXT
);
INSERT INTO jobs (id, source, params, status, counts, created_at)
VALUES ('viejo', 'library', '{}', 'completed', '{}', '2026-12-01T00:00:00+00:00');
"""


@pytest.fixture
def stores(tmp_path):
    store = JobStore(tmp_path / "fmh.sqlite3")
    yield store, TracklistStore(store)
    store.close()


def add_search(store, tracklists):
    job = store.create_job(SOURCE_TRACKLIST, {"lists": ["Hardcore"]})
    tracklists.save_tracklist(job["id"], 0, "Hardcore", "hardcore.xlsx", "Hoja1", {"title": 2}, 1, [
        {"position": 1, "artist": "Angerfist", "title": "Dominator", "version": "", "extra": {"Año": "2004"}},
        {"position": 2, "artist": "DJ D", "title": "D-Power", "version": ""},
    ])
    return job["id"]


def test_old_database_gets_the_phase_column(tmp_path):
    database = tmp_path / "fmh.sqlite3"
    connection = sqlite3.connect(database)
    connection.executescript(OLD_JOBS_TABLE)
    connection.close()

    store = JobStore(database)
    store.set_phase("viejo", "indexing")

    assert store.get_job("viejo")["phase"] == "indexing"
    store.close()


def test_deleting_a_job_deletes_its_lists_but_not_the_index_or_cache(stores):
    store, tracklists = stores
    job_id = add_search(store, tracklists)
    tracklists.save_candidates(job_id, 0, 1, [("/V/a.flac", 98.0, True)], "sure")
    tracklists.save_index_rows([IndexRow("/V/a.flac", 10, 20)])
    tracklists.save_analysis("/V/a.flac", (10, 20), {"classification": "legitimate"})
    store.finish_job(job_id, "completed")

    store.delete_jobs_finished_before(datetime.now(timezone.utc) + timedelta(seconds=1))

    assert tracklists.list_tracklists(job_id) == []
    assert tracklists.list_tracks(job_id) == ([], 0)
    assert tracklists.candidates(job_id) == {}
    assert "/V/a.flac" in tracklists.index_rows("/V")
    assert tracklists.cached_analysis("/V/a.flac", (10, 20)) is not None


def test_tracks_are_saved_pending_in_list_order(stores):
    store, tracklists = stores
    job_id = add_search(store, tracklists)

    tracks, total = tracklists.list_tracks(job_id)

    assert total == 2
    assert [(t["position"], t["title"], t["state"]) for t in tracks] == [(1, "Dominator", "pending"),
                                                                         (2, "D-Power", "pending")]
    assert tracks[0]["extra"] == {"Año": "2004"}
    assert tracklists.list_tracklists(job_id)[0]["mapping"] == {"title": 2}


def test_evaluation_manual_choice_and_filters(stores):
    store, tracklists = stores
    job_id = add_search(store, tracklists)
    tracklists.save_candidates(job_id, 0, 1, [("/V/a.flac", 98.0, True), ("/V/b.mp3", 70.0, False)], "review")
    tracklists.save_candidates(job_id, 0, 2, [], None)
    tracklists.set_evaluation(job_id, 0, 1, "optimal", "FLAC legítimo", "/V/a.flac")
    tracklists.set_evaluation(job_id, 0, 2, "not_found", "No encontrada", None)

    assert tracklists.list_tracks(job_id, states=["not_found"])[1] == 1
    assert [t["position"] for t in tracklists.list_tracks(job_id, review=True)[0]] == [1]
    assert tracklists.state_counts(job_id) == {"optimal": 1, "low_quality": 0, "not_found": 1, "pending": 0,
                                               "review": 1}
    assert tracklists.candidates(job_id, 0, 1)[(0, 1)] == [
        {"host_path": "/V/a.flac", "score": 98.0, "accepted": True},
        {"host_path": "/V/b.mp3", "score": 70.0, "accepted": False}]

    # Una elección manual resuelve la duda
    assert tracklists.set_manual_choice(job_id, 0, 1, "/V/b.mp3")
    assert tracklists.get_track(job_id, 0, 1)["manual_choice"] == "/V/b.mp3"
    assert tracklists.state_counts(job_id)["review"] == 0
    assert not tracklists.set_manual_choice(job_id, 0, 99, None)


def test_index_rows_are_limited_to_the_folder_even_with_wildcards_in_names(stores):
    _, tracklists = stores
    tracklists.save_index_rows([IndexRow("/V/Musica_1/a.flac", 1, 1), IndexRow("/V/Musica%/b.flac", 1, 1),
                                IndexRow("/V/Musica_10/c.flac", 1, 1), IndexRow("/V/Musica_1/sub/d.wav", 1, 1)])

    assert sorted(tracklists.index_rows("/V/Musica_1")) == ["/V/Musica_1/a.flac", "/V/Musica_1/sub/d.wav"]


def test_index_update_and_delete(stores):
    _, tracklists = stores
    tracklists.save_index_rows([IndexRow("/V/a.flac", 1, 1, "Angerfist", "Dominator")])
    tracklists.save_index_rows([IndexRow("/V/a.flac", 2, 3, "Angerfist", "Dominator (VIP)")])
    tracklists.save_analysis("/V/a.flac", (2, 3), {"classification": "fake"})

    assert tracklists.index_rows("/V")["/V/a.flac"] == IndexRow("/V/a.flac", 2, 3, "Angerfist", "Dominator (VIP)")

    tracklists.delete_index_rows(["/V/a.flac"])
    assert tracklists.index_rows("/V") == {}
    assert tracklists.cached_analyses(["/V/a.flac"]) == {}


def test_cache_entry_with_other_size_or_date_is_not_returned(stores):
    _, tracklists = stores
    tracklists.save_analysis("/V/a.flac", (100, 5), {"classification": "legitimate"})

    assert tracklists.cached_analysis("/V/a.flac", (100, 5)) == {"classification": "legitimate"}
    assert tracklists.cached_analysis("/V/a.flac", (101, 5)) is None
    assert tracklists.cached_analysis("/V/a.flac", (100, 6)) is None
    assert tracklists.cached_analyses(["/V/a.flac", "/V/otro.flac"]) == {"/V/a.flac": {"classification": "legitimate"}}


def test_searches_from_before_playlists_become_tables(tmp_path):
    database = tmp_path / "fmh.sqlite3"
    store = JobStore(database)
    job_id = add_search(store, TracklistStore(store))
    store.close()
    # Se deja la base como la creaba la versión sin playlists
    connection = sqlite3.connect(database)
    connection.executescript("ALTER TABLE tracklists DROP COLUMN kind; ALTER TABLE tracks DROP COLUMN source_path;"
                             "ALTER TABLE tracks DROP COLUMN located_path;")
    connection.close()

    store = JobStore(database)
    tracklists = TracklistStore(store)

    assert tracklists.list_tracklists(job_id)[0]["kind"] == "table"
    tracks, total = tracklists.list_tracks(job_id)
    assert total == 2
    assert all(t["source_path"] is None and t["outcome"] is None for t in tracks)
    store.close()
