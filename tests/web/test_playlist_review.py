"""Revisión de playlists ya hechas: de la subida a la descarga."""

import io
import json
import zipfile

import pytest

from src.tracklists.exporters import PlaylistTrack, to_nml
from src.tracklists.playlists import read_playlists
from tests.tracklists.helpers import csv_bytes
from tests.web.conftest import wait_for_job
from tests.web.fakes import quick_analyze

DISCO = "/Volumes/Disco/Musica"
OUTSIDE = "/Users/ana/Downloads/descarga.wav"


class RecordingAnalyze:
    def __init__(self):
        self.paths = []

    def __call__(self, path, display_path=None):
        self.paths.append(display_path)
        return quick_analyze(path, display_path)


@pytest.fixture
def analyze():
    return RecordingAnalyze()


@pytest.fixture
def api(make_client, host_settings, host, analyze):
    root = host / "Volumes" / "Disco" / "Musica"
    for name in ("Angerfist - Dominator.wav", "Otra/Angerfist - Dominator.flac",
                 "Neophyte - Braincracking fake.flac", "Otra/Neophyte - Braincracking.wav",
                 "Vortex - Only fake.flac", "Movida/Polaris - Another World.wav",
                 "1/A.wav", "2/A.wav", "Promo - Song.m4a"):
        path = root / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"x")
    client = make_client(analyze=analyze, app_settings=host_settings)
    client.folder_id = client.post("/api/library/folders", json={"host_path": DISCO}).json()["id"]
    return client


TRACKS = [
    PlaylistTrack(f"{DISCO}/Angerfist - Dominator.wav", "Angerfist", "Dominator"),
    PlaylistTrack(f"{DISCO}/Neophyte - Braincracking fake.flac", "Neophyte", "Braincracking"),
    PlaylistTrack(f"{DISCO}/Vortex - Only fake.flac", "Vortex", "Only"),
    PlaylistTrack(f"{DISCO}/Vieja/Polaris - Another World.wav", "Polaris", "Another World"),
    PlaylistTrack(f"{DISCO}/Vieja/A.wav", "Nadie", "Desconocida"),
    PlaylistTrack(OUTSIDE, "Ana", "Descarga"),
    PlaylistTrack("/etc/passwd", "Root", "Prohibida"),
    PlaylistTrack(f"{DISCO}/Promo - Song.m4a", "Promo", "Song"),
]
OUTCOMES = ["keep", "replace", "no_better", "keep", "missing", "keep", "missing", "no_better"]


def upload(name, data):
    return [("files", (name, data, "application/octet-stream"))]


def review(api, name, data, **form):
    return api.post("/api/tracklist-jobs", files=upload(name, data),
                    data={"folder_ids": [api.folder_id], **form})


def tracks_of(api, job_id, **params):
    return api.get(f"/api/tracklist-jobs/{job_id}/tracks", params=params).json()["items"]


@pytest.fixture
def job_id(api):
    response = review(api, "Nostalgic.nml", to_nml("Nostalgic", TRACKS))
    assert response.status_code == 201, response.text
    assert wait_for_job(api, response.json()["id"])["status"] == "completed"
    return response.json()["id"]


def test_each_song_gets_its_outcome(api, job_id):
    tracks = tracks_of(api, job_id)

    assert [t["outcome"] for t in tracks] == OUTCOMES
    assert tracks[1]["chosen"]["host_path"] == f"{DISCO}/Otra/Neophyte - Braincracking.wav"
    assert tracks[3]["located_path"] == f"{DISCO}/Movida/Polaris - Another World.wav"
    assert "M4A" in api.get(f"/api/tracklist-jobs/{job_id}/tracks/0/8").json()["chosen"]["reason"]
    assert [t["position"] for t in tracks_of(api, job_id, outcome="missing")] == [5, 7]


def test_other_copies_are_not_analyzed_if_the_file_is_good(api, job_id, analyze):
    assert f"{DISCO}/Otra/Angerfist - Dominator.flac" not in analyze.paths
    assert OUTSIDE in analyze.paths
    assert not any("passwd" in path or path.endswith(".m4a") for path in analyze.paths)


def test_revised_playlist_keeps_every_song_with_a_file(api, job_id):
    response = api.get(f"/api/tracklist-jobs/{job_id}/playlists/0.nml")

    [playlist] = read_playlists("x.nml", response.content)
    assert playlist.name == "Nostalgic (revisada)"
    assert [t.title for t in playlist.tracks] == ["Dominator", "Braincracking", "Only", "Another World",
                                                  "Descarga", "Song"]
    assert playlist.tracks[1].source_path == f"{DISCO}/Otra/Neophyte - Braincracking.wav"
    archive = zipfile.ZipFile(io.BytesIO(api.get(f"/api/tracklist-jobs/{job_id}/playlists.zip?format=nml").content))
    [zipped] = read_playlists("x.nml", archive.read("Nostalgic (revisada).nml"))
    assert zipped.tracks == playlist.tracks
    [summary] = api.get(f"/api/tracklist-jobs/{job_id}/lists").json()
    assert (summary["kind"], summary["exported"], summary["replaced"]) == ("playlist", 6, 1)
    assert summary["outcomes"] == {"keep": 3, "replace": 1, "review": 0, "no_better": 2, "missing": 2}


def test_going_back_to_the_original_file(api, job_id):
    source = f"{DISCO}/Neophyte - Braincracking fake.flac"
    url = f"/api/tracklist-jobs/{job_id}/tracks/0/2"
    assert [c["host_path"] for c in api.get(url).json()["candidates"] if c["source"]] == [source]

    track = api.put(f"{url}/choice", json={"host_path": source}).json()
    assert (track["outcome"], track["chosen"]["host_path"]) == ("keep", source)

    # Al repetir se conservan la elección y el origen
    rerun = api.post(f"/api/tracklist-jobs/{job_id}/rerun").json()["id"]
    wait_for_job(api, rerun)
    assert [t["outcome"] for t in tracks_of(api, rerun)] == ["keep", "keep", *OUTCOMES[2:]]

    assert api.put(f"{url}/choice", json={"auto": True}).json()["outcome"] == "replace"


def test_m3u_with_relative_names_uses_the_tags_or_the_file_name(api):
    response = review(api, "disco.m3u", b"Neophyte - Braincracking fake.flac\r\nAngerfist - Dominator.wav\r\n")
    wait_for_job(api, response.json()["id"])

    assert [(t["artist"], t["outcome"]) for t in tracks_of(api, response.json()["id"])] == [
        ("Neophyte", "no_better"), ("Angerfist", "keep")]


def test_only_the_selected_playlists_are_reviewed(api):
    data = to_nml("Una", TRACKS[:1])
    preview = api.post("/api/tracklists/preview", files=upload("una.nml", data)).json()
    assert [(p["kind"], p["sheet_name"], p["track_count"], p["mapping"]) for p in preview] == [
        ("playlist", "Una", 1, None)]

    assert review(api, "una.nml", data, playlists="[]").status_code == 400
    assert review(api, "una.nml", data, playlists="roto").status_code == 400
    selected = json.dumps([{"file_name": "una.nml", "sheet_name": "Una"}])
    assert review(api, "una.nml", data, playlists=selected).status_code == 201


def test_tables_have_no_outcome_and_broken_playlists_are_rejected(api):
    table = review(api, "lista.csv", csv_bytes([["Artista", "Tema"], ["Vortex", "Only"]]), playlists="[]")
    wait_for_job(api, table.json()["id"])

    assert [(t["outcome"], t["state"]) for t in tracks_of(api, table.json()["id"])] == [(None, "low_quality")]
    assert api.get(f"/api/tracklist-jobs/{table.json()['id']}/lists").json()[0]["exported"] == 0
    assert api.post("/api/tracklists/preview", files=upload("rota.nml", b"<NML>")).status_code == 400


def test_a_better_copy_with_another_length_waits_for_the_user(api, host):
    music = host / "Volumes" / "Disco" / "Musica"
    (music / "Milk Inc - Land fake.flac").write_bytes(b"x")
    (music / "Otra" / "Milk Inc - Land (corto).wav").write_bytes(b"x")
    source, radio = f"{DISCO}/Milk Inc - Land fake.flac", f"{DISCO}/Otra/Milk Inc - Land (corto).wav"
    job_id = review(api, "a.nml", to_nml("A", [PlaylistTrack(source, "Milk Inc", "Land")])).json()["id"]
    wait_for_job(api, job_id)
    url = f"/api/tracklist-jobs/{job_id}/tracks/0/1/choice"

    [track] = tracks_of(api, job_id, outcome="review")
    assert (track["chosen"]["host_path"], track["review"]) == (source, True)

    assert api.put(url, json={"host_path": radio}).json()["outcome"] == "replace"
    assert api.put(url, json={"auto": True}).json()["outcome"] == "review"
    assert api.put(url, json={"host_path": source}).json()["outcome"] == "keep"


def test_doubtful_match_of_a_missing_file_is_not_exported(api, host):
    (host / "Volumes" / "Disco" / "Musica" / "Miguel Serna - Flying free.wav").write_bytes(b"x")
    lost = PlaylistTrack(f"{DISCO}/Vieja/Free.mp3", "Miguel Serna", "Free")
    job_id = review(api, "a.nml", to_nml("A", [lost])).json()["id"]
    wait_for_job(api, job_id)

    [track] = tracks_of(api, job_id, outcome="missing")
    assert track["review"] and track["chosen"]
    assert api.get(f"/api/tracklist-jobs/{job_id}/lists").json()[0]["exported"] == 0

    api.put(f"/api/tracklist-jobs/{job_id}/tracks/0/1/choice", json={"host_path": track["chosen"]["host_path"]})
    assert api.get(f"/api/tracklist-jobs/{job_id}/lists").json()[0]["exported"] == 1
