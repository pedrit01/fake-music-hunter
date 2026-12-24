"""API de listas de canciones: vista previa, búsqueda, revisión y repetición."""

import json
import shutil

import pytest

from tests.tracklists.helpers import HARDCORE_ROWS, JARKO_ROWS, csv_bytes, xlsx_bytes
from tests.web.conftest import wait_for_job

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DISCO = "/Volumes/Disco/Musica"

LIST_ROWS = [["Artista", "Tema", "Versión"],
             ["Angerfist", "Dominator", ""],
             ["Tha Playah", "Mastah of Shock", "Angerfist Remix"],
             ["Polaris", "Another World", ""]]


@pytest.fixture
def music(host):
    """Canciones en /Volumes/Disco/Musica del host falso."""
    root = host / "Volumes" / "Disco" / "Musica"
    (root / "Angerfist").mkdir()
    (root / "Angerfist" / "Angerfist - Dominator.flac").write_bytes(b"x")
    (root / "Angerfist" / "Angerfist - Dominator (fake).wav").write_bytes(b"x")
    (root / "Tha Playah - Mastah of Shock (Angerfist Remix).mp3").write_bytes(b"x")
    (root / "Tha Playah - Mastah of Shock (Neophyte Remix).mp3").write_bytes(b"x")
    return root


@pytest.fixture
def api(make_client, host_settings, music):
    return make_client(app_settings=host_settings)


@pytest.fixture
def folder_id(api):
    return api.post("/api/library/folders", json={"host_path": DISCO}).json()["id"]


def upload(*files):
    return [("files", (name, data, XLSX if name.endswith(".xlsx") else "text/csv")) for name, data in files]


def start_search(api, folder_ids, files, mappings=None):
    data = {"folder_ids": folder_ids}
    if mappings is not None:
        data["mappings"] = json.dumps(mappings)
    return api.post("/api/tracklist-jobs", files=upload(*files), data=data)


def tracks_of(api, job_id, **params):
    return api.get(f"/api/tracklist-jobs/{job_id}/tracks", params=params).json()["items"]


# --- Vista previa ----------------------------------------------------------------

def test_preview_of_several_files_keeps_their_order(api):
    response = api.post("/api/tracklists/preview", files=upload(
        ("Hardcore-Internacional.xlsx", xlsx_bytes({"Hardcore": HARDCORE_ROWS})),
        ("Cantaditas.csv", csv_bytes(LIST_ROWS))))

    assert response.status_code == 200
    hardcore, cantaditas = response.json()
    assert (hardcore["name"], hardcore["track_count"]) == ("Hardcore internacional", 3)
    assert hardcore["mapping"] == {"title": 2, "artist": 1, "version": 3, "title_has_version": False,
                                   "header_row": 1}
    assert hardcore["raw_rows"][1] == ["N.º", "Artista", "Tema", "Versión / edición"]
    assert hardcore["sample"][1]["version"] == "Angerfist Remix"
    assert (cantaditas["sheet_name"], cantaditas["track_count"]) == (None, 3)


def test_preview_reports_the_sheet_without_header(api):
    data = xlsx_bytes({"Temas": JARKO_ROWS, "Notas": [["Comprar cables"]]})

    temas, notas = api.post("/api/tracklists/preview", files=upload(("Jarko.xlsx", data))).json()

    assert temas["sample"][1] == {"position": 2, "artist": "Bossma 7", "title": "Heroes",
                                  "version": "DJ Juanma Remix"}
    assert notas["mapping"] is None and notas["track_count"] == 0
    assert "cabecera" in notas["warning"]


def test_preview_with_a_different_title_column(api):
    rows = [["Artista", "Tema", "Notas"], ["Polaris", "pendiente", "Another World"]]
    mapping = [{"file_name": "lista.csv", "sheet_name": None, "title": 2, "artist": 0, "header_row": 0}]

    [preview] = api.post("/api/tracklists/preview", files=upload(("lista.csv", csv_bytes(rows))),
                         data={"mappings": json.dumps(mapping)}).json()

    assert preview["sample"][0]["title"] == "Another World"


@pytest.mark.parametrize("name, data", [("lista.pdf", b"%PDF"), ("lista.xlsx", b"roto")])
def test_preview_rejects_invalid_files(api, name, data):
    response = api.post("/api/tracklists/preview", files=upload(("buena.csv", csv_bytes(LIST_ROWS)), (name, data)))

    assert response.status_code == 400
    assert name in response.json()["detail"]


def test_preview_rejects_a_mapping_outside_the_columns(api):
    mapping = [{"file_name": "lista.csv", "sheet_name": None, "title": 9, "header_row": 0}]

    response = api.post("/api/tracklists/preview", files=upload(("lista.csv", csv_bytes(LIST_ROWS))),
                        data={"mappings": json.dumps(mapping)})

    assert response.status_code == 400


# --- Búsqueda --------------------------------------------------------------------

def test_search_finds_the_best_copies(api, folder_id):
    response = start_search(api, [folder_id], [("Cantaditas.csv", csv_bytes(LIST_ROWS))])
    assert response.status_code == 201
    job = wait_for_job(api, response.json()["id"])

    assert job["status"] == "completed"
    assert job["source"] == "tracklist"
    assert job["params"]["folders"] == [{"folder_id": folder_id, "host_path": DISCO}]
    assert job["counts"] == {"optimal": 2, "low_quality": 0, "not_found": 1, "pending": 0, "review": 0}

    tracks = tracks_of(api, job["id"])
    assert [(t["title"], t["state"]) for t in tracks] == [
        ("Dominator", "optimal"), ("Mastah of Shock", "optimal"), ("Another World", "not_found")]
    assert tracks[0]["chosen"]["host_path"] == f"{DISCO}/Angerfist/Angerfist - Dominator.flac"
    assert tracks[0]["chosen"]["classification"] == "legitimate"
    assert tracks[1]["chosen"]["file_name"] == "Tha Playah - Mastah of Shock (Angerfist Remix).mp3"


def test_search_with_several_folders(api, folder_id, host):
    downloads = host / "Users" / "ana" / "Downloads"
    (downloads / "Polaris - Another World.wav").write_bytes(b"x")
    other = api.post("/api/library/folders", json={"host_path": "/Users/ana/Downloads"}).json()["id"]

    job_id = start_search(api, [folder_id, other], [("lista.csv", csv_bytes(LIST_ROWS))]).json()["id"]
    wait_for_job(api, job_id)

    another_world = tracks_of(api, job_id)[2]
    assert another_world["chosen"]["host_path"] == "/Users/ana/Downloads/Polaris - Another World.wav"


def test_search_rejects_the_fixed_folder(api):
    response = start_search(api, ["music"], [("lista.csv", csv_bytes(LIST_ROWS))])

    assert response.status_code == 400
    assert "/music" in response.json()["detail"]


def test_search_rejects_unknown_and_unavailable_folders(api, folder_id, music):
    assert start_search(api, ["no-existe"], [("lista.csv", csv_bytes(LIST_ROWS))]).status_code == 404

    shutil.rmtree(music)   # el disco se ha desconectado
    response = start_search(api, [folder_id], [("lista.csv", csv_bytes(LIST_ROWS))])
    assert response.status_code == 404
    assert DISCO in response.json()["detail"]
    assert api.get("/api/jobs").json()["total"] == 0


def test_search_without_tracks_or_folders_is_rejected(api, folder_id):
    assert start_search(api, [folder_id], [("vacia.csv", csv_bytes([["Notas"], ["nada"]]))]).status_code == 400
    response = api.post("/api/tracklist-jobs", files=upload(("lista.csv", csv_bytes(LIST_ROWS))))
    assert response.status_code == 422


def test_search_uses_the_confirmed_mapping(api, folder_id):
    rows = [["Artista", "Pendiente", "Tema"], ["Angerfist", "x", "Dominator"]]
    mapping = [{"file_name": "lista.csv", "sheet_name": None, "title": 2, "artist": 0, "header_row": 0}]

    job_id = start_search(api, [folder_id], [("lista.csv", csv_bytes(rows))], mapping).json()["id"]
    wait_for_job(api, job_id)

    assert tracks_of(api, job_id)[0]["state"] == "optimal"


# --- Consulta y revisión ------------------------------------------------------------

@pytest.fixture
def search(api, folder_id):
    job_id = start_search(api, [folder_id], [("Cantaditas.csv", csv_bytes(LIST_ROWS))]).json()["id"]
    wait_for_job(api, job_id)
    return job_id


def test_lists_and_filters(api, search):
    [summary] = api.get(f"/api/tracklist-jobs/{search}/lists").json()
    assert summary["name"] == "Cantaditas"
    assert summary["counts"] == {"optimal": 2, "low_quality": 0, "not_found": 1, "pending": 0, "review": 0}

    assert [t["title"] for t in tracks_of(api, search, state="not_found")] == ["Another World"]
    assert len(tracks_of(api, search, list=0)) == 3
    assert api.get(f"/api/tracklist-jobs/{search}/tracks", params={"state": "otro"}).status_code == 422
    assert api.get("/api/tracklist-jobs/no-existe/tracks").status_code == 404


def test_track_detail_lists_its_candidates(api, search):
    detail = api.get(f"/api/tracklist-jobs/{search}/tracks/0/1").json()

    paths = [c["file_name"] for c in detail["candidates"]]
    assert sorted(paths) == ["Angerfist - Dominator (fake).wav", "Angerfist - Dominator.flac"]
    chosen = [c for c in detail["candidates"] if c["chosen"]]
    assert [c["file_name"] for c in chosen] == ["Angerfist - Dominator.flac"]
    assert api.get(f"/api/tracklist-jobs/{search}/tracks/0/99").status_code == 404


def test_choose_another_copy_none_and_auto(api, search):
    url = f"/api/tracklist-jobs/{search}/tracks/0/1/choice"
    fake = f"{DISCO}/Angerfist/Angerfist - Dominator (fake).wav"

    chosen = api.put(url, json={"host_path": fake}).json()
    assert (chosen["state"], chosen["manual_choice"]) == ("low_quality", fake)
    assert api.get(f"/api/jobs/{search}").json()["counts"]["low_quality"] == 1

    assert api.put(url, json={"none": True}).json()["state"] == "not_found"
    assert api.get(f"/api/jobs/{search}").json()["counts"]["not_found"] == 2

    back = api.put(url, json={"auto": True}).json()
    assert (back["state"], back["manual_choice"]) == ("optimal", None)


def test_invalid_choices(api, search):
    url = f"/api/tracklist-jobs/{search}/tracks/0/1/choice"

    assert api.put(url, json={}).status_code == 400
    assert api.put(url, json={"none": True, "auto": True}).status_code == 400
    assert api.put(url, json={"host_path": "/etc/passwd"}).status_code == 400


def test_review_count_matches_the_job_counts(api, folder_id, host):
    (host / "Volumes" / "Disco" / "Musica" / "D2. Weekend.wav").write_bytes(b"x")
    rows = [["Artista", "Tema"], ["Versus", "Weekend"], ["Angerfist", "Dominator"]]
    job_id = start_search(api, [folder_id], [("lista.csv", csv_bytes(rows))]).json()["id"]
    job = wait_for_job(api, job_id)

    review = tracks_of(api, job_id, review="true")
    assert [t["title"] for t in review] == ["Weekend"]
    assert job["counts"]["review"] == len(review) == 1

    path = f"{DISCO}/D2. Weekend.wav"
    api.put(f"/api/tracklist-jobs/{job_id}/tracks/0/1/choice", json={"host_path": path})
    assert api.get(f"/api/jobs/{job_id}").json()["counts"]["review"] == 0
    assert tracks_of(api, job_id, review="true") == []


def test_rerun_keeps_manual_choices(api, search):
    fake = f"{DISCO}/Angerfist/Angerfist - Dominator (fake).wav"
    api.put(f"/api/tracklist-jobs/{search}/tracks/0/1/choice", json={"host_path": fake})

    response = api.post(f"/api/tracklist-jobs/{search}/rerun")
    assert response.status_code == 201
    rerun = wait_for_job(api, response.json()["id"])

    assert rerun["id"] != search
    first = tracks_of(api, rerun["id"])[0]
    assert (first["manual_choice"], first["state"]) == (fake, "low_quality")
    assert api.get(f"/api/tracklist-jobs/{rerun['id']}/lists").json()[0]["name"] == "Cantaditas"


def test_tracklist_endpoints_reject_analysis_jobs(api):
    job_id = api.post("/api/jobs", json={}).json()["id"]
    wait_for_job(api, job_id)

    assert api.get(f"/api/tracklist-jobs/{job_id}/tracks").status_code == 404
    assert api.post(f"/api/tracklist-jobs/{job_id}/rerun").status_code == 404


# --- Descargas ----------------------------------------------------------------------

def playlist_keys(api, job_id, list_idx=0):
    import xml.etree.ElementTree as ElementTree
    response = api.get(f"/api/tracklist-jobs/{job_id}/playlists/{list_idx}.nml")
    assert response.status_code == 200
    root = ElementTree.fromstring(response.content)
    return [key.get("KEY") for key in root.iter("PRIMARYKEY")], response


def test_playlist_reflects_manual_review(api, search):
    keys, response = playlist_keys(api, search)
    assert keys == ["Disco/:Musica/:Angerfist/:Angerfist - Dominator.flac",
                    "Disco/:Musica/:Tha Playah - Mastah of Shock (Angerfist Remix).mp3"]
    assert response.headers["x-playlist-tracks"] == "2"
    assert "Cantaditas.nml" in response.headers["content-disposition"]

    api.put(f"/api/tracklist-jobs/{search}/tracks/0/1/choice", json={"none": True})
    keys, _ = playlist_keys(api, search)
    assert keys == ["Disco/:Musica/:Tha Playah - Mastah of Shock (Angerfist Remix).mp3"]


def test_m3u8_and_zip(api, folder_id):
    files = [("Uno.csv", csv_bytes(LIST_ROWS)), ("Dos.csv", csv_bytes([["Artista", "Tema"], ["Nadie", "Nada"]]))]
    job_id = start_search(api, [folder_id], files).json()["id"]
    wait_for_job(api, job_id)

    m3u8 = api.get(f"/api/tracklist-jobs/{job_id}/playlists/0.m3u8").text.splitlines()
    assert m3u8[0] == "#EXTM3U"
    assert m3u8[2] == f"{DISCO}/Angerfist/Angerfist - Dominator.flac"

    empty = api.get(f"/api/tracklist-jobs/{job_id}/playlists/1.nml")
    assert empty.headers["x-playlist-tracks"] == "0"

    import io
    import zipfile
    archive = zipfile.ZipFile(io.BytesIO(api.get(f"/api/tracklist-jobs/{job_id}/playlists.zip?format=m3u8").content))
    assert archive.namelist() == ["Uno.m3u8", "Dos.m3u8"]
    assert api.get(f"/api/tracklist-jobs/{job_id}/playlists/5.nml").status_code == 404
    assert api.get(f"/api/tracklist-jobs/{job_id}/playlists/0.pls").status_code == 422


def test_boot_volume_comes_from_the_volumes_link(api, folder_id, host):
    (host / "Users" / "ana" / "Downloads" / "Polaris - Another World.wav").write_bytes(b"x")
    downloads = api.post("/api/library/folders", json={"host_path": "/Users/ana/Downloads"}).json()["id"]
    job_id = start_search(api, [downloads], [("lista.csv", csv_bytes(LIST_ROWS))]).json()["id"]
    wait_for_job(api, job_id)

    keys, _ = playlist_keys(api, job_id)

    assert keys == ["Macintosh HD/:Users/:ana/:Downloads/:Polaris - Another World.wav"]


def test_report_lists_tracks_to_improve(api, search):
    fake = f"{DISCO}/Angerfist/Angerfist - Dominator (fake).wav"
    api.put(f"/api/tracklist-jobs/{search}/tracks/0/1/choice", json={"host_path": fake})

    import csv
    import io
    text = api.get(f"/api/tracklist-jobs/{search}/report.csv").content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    assert [(row[1], row[3], row[6]) for row in rows[1:]] == [("1", "Dominator", "WAV fake"),
                                                              ("3", "Another World", "No encontrada")]
    assert rows[1][7] == fake

    from openpyxl import load_workbook
    workbook = load_workbook(io.BytesIO(api.get(f"/api/tracklist-jobs/{search}/report.xlsx").content))
    assert workbook.active.max_row == 3
