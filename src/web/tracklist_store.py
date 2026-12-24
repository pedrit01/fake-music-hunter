"""
Persistencia de las búsquedas de listas, del índice de archivos y de la caché
de análisis.

Usa la misma base de datos (y el mismo candado) que JobStore. Las listas,
canciones y candidatos cuelgan de un trabajo y se borran con él; el índice y
la caché no pertenecen a ningún trabajo y sobreviven a la retención.
"""

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, Optional, Sequence

from src.web.store import JobStore

_SCHEMA = """
-- Archivos de las carpetas de la biblioteca, para no releer sus etiquetas
-- mientras no cambien su tamaño ni su fecha de modificación
CREATE TABLE IF NOT EXISTS file_index (
    host_path   TEXT PRIMARY KEY,
    size        INTEGER NOT NULL,
    mtime_ns    INTEGER NOT NULL,
    tag_artist  TEXT NOT NULL DEFAULT '',
    tag_title   TEXT NOT NULL DEFAULT '',
    tags_version INTEGER NOT NULL DEFAULT 0,
    indexed_at  TEXT NOT NULL
);

-- Último análisis de cada archivo, válido mientras no cambien tamaño ni fecha
CREATE TABLE IF NOT EXISTS analysis_cache (
    host_path    TEXT PRIMARY KEY,
    size         INTEGER NOT NULL,
    mtime_ns     INTEGER NOT NULL,
    result       TEXT NOT NULL,
    analyzed_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tracklists (
    job_id        TEXT NOT NULL REFERENCES jobs (id) ON DELETE CASCADE,
    list_idx      INTEGER NOT NULL,
    name          TEXT NOT NULL,
    file_name     TEXT NOT NULL,
    sheet_name    TEXT,
    mapping       TEXT NOT NULL,
    ignored_rows  INTEGER NOT NULL DEFAULT 0,
    kind          TEXT NOT NULL DEFAULT 'table',
    PRIMARY KEY (job_id, list_idx)
);

CREATE TABLE IF NOT EXISTS tracks (
    job_id         TEXT NOT NULL,
    list_idx       INTEGER NOT NULL,
    position       INTEGER NOT NULL,
    artist         TEXT NOT NULL,
    title          TEXT NOT NULL,
    version        TEXT NOT NULL,
    extra          TEXT NOT NULL,
    state          TEXT NOT NULL,
    reason         TEXT NOT NULL DEFAULT '',
    confidence     TEXT,
    chosen_path    TEXT,
    manual_choice  TEXT,
    -- Solo en las playlists: el archivo que dice la lista y el que se ha encontrado
    source_path    TEXT,
    located_path   TEXT,
    PRIMARY KEY (job_id, list_idx, position),
    FOREIGN KEY (job_id, list_idx) REFERENCES tracklists (job_id, list_idx) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_tracks_state ON tracks (job_id, state);

CREATE TABLE IF NOT EXISTS track_candidates (
    job_id     TEXT NOT NULL,
    list_idx   INTEGER NOT NULL,
    position   INTEGER NOT NULL,
    rank       INTEGER NOT NULL,
    host_path  TEXT NOT NULL,
    score      REAL NOT NULL,
    accepted   INTEGER NOT NULL,
    PRIMARY KEY (job_id, list_idx, position, rank),
    FOREIGN KEY (job_id, list_idx, position) REFERENCES tracks (job_id, list_idx, position) ON DELETE CASCADE
);
"""

# Resultado de revisar una canción de una playlist; nulo en las listas XLSX/CSV
# y mientras está pendiente. Se calcula para que siga siempre a la elección actual
OUTCOMES = ("keep", "replace", "review", "no_better", "missing")
_OUTCOME = """CASE
    WHEN source_path IS NULL OR state = 'pending' THEN NULL
    WHEN located_path IS NULL THEN 'missing'
    WHEN chosen_path IS NOT NULL AND chosen_path != located_path THEN 'replace'
    WHEN state = 'optimal' OR manual_choice = located_path THEN 'keep'
    WHEN confidence = 'review' AND manual_choice IS NULL THEN 'review'
    ELSE 'no_better' END"""
_SELECT_TRACKS = f"SELECT *, {_OUTCOME} AS outcome FROM tracks"

# Ruta de un archivo en el Mac → (tamaño, fecha de modificación en ns)
FileStat = tuple[int, int]


@dataclass(frozen=True)
class IndexRow:
    host_path: str
    size: int
    mtime_ns: int
    tag_artist: str = ""
    tag_title: str = ""
    tags_version: int = 0      # versión de la lectura de etiquetas con la que se leyeron


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _under(folder: str) -> tuple[str, str]:
    """Límites para buscar las rutas dentro de una carpeta sin usar LIKE.

    LIKE trataría `%` y `_` de los nombres como comodines. Todas las rutas que
    empiezan por "carpeta/" están entre "carpeta/" y "carpeta0" ("0" es el
    carácter siguiente a "/").
    """
    prefix = folder.rstrip("/") + "/"
    return prefix, prefix[:-1] + "0"


def _migrate(db) -> None:
    """Columnas añadidas a tablas de bases creadas por versiones anteriores."""
    index_columns = {row["name"] for row in db.execute("PRAGMA table_info(file_index)")}
    if "tags_version" not in index_columns:
        # Las filas antiguas quedan con la versión 0 y se releen en la próxima búsqueda
        db.execute("ALTER TABLE file_index ADD COLUMN tags_version INTEGER NOT NULL DEFAULT 0")
    if "kind" not in {row["name"] for row in db.execute("PRAGMA table_info(tracklists)")}:
        db.execute("ALTER TABLE tracklists ADD COLUMN kind TEXT NOT NULL DEFAULT 'table'")
    track_columns = {row["name"] for row in db.execute("PRAGMA table_info(tracks)")}
    for column in ("source_path", "located_path"):
        if column not in track_columns:
            db.execute(f"ALTER TABLE tracks ADD COLUMN {column} TEXT")


class TracklistStore:
    def __init__(self, store: JobStore):
        self._store = store
        with store.write() as db:
            db.executescript(_SCHEMA)
            _migrate(db)

    # --- Índice de archivos ----------------------------------------------

    def index_rows(self, folder: str) -> dict[str, IndexRow]:
        low, high = _under(folder)
        with self._store.read() as db:
            rows = db.execute("SELECT * FROM file_index WHERE host_path >= ? AND host_path < ?",
                              (low, high)).fetchall()
        return {row["host_path"]: IndexRow(row["host_path"], row["size"], row["mtime_ns"],
                                           row["tag_artist"], row["tag_title"], row["tags_version"])
                for row in rows}

    def save_index_rows(self, rows: Iterable[IndexRow]) -> None:
        now = _now()
        with self._store.write() as db:
            db.executemany(
                "INSERT INTO file_index (host_path, size, mtime_ns, tag_artist, tag_title, tags_version, indexed_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (host_path) DO UPDATE SET size = excluded.size, "
                "mtime_ns = excluded.mtime_ns, tag_artist = excluded.tag_artist, "
                "tag_title = excluded.tag_title, tags_version = excluded.tags_version, "
                "indexed_at = excluded.indexed_at",
                [(row.host_path, row.size, row.mtime_ns, row.tag_artist, row.tag_title, row.tags_version, now)
                 for row in rows])

    def delete_index_rows(self, host_paths: Sequence[str]) -> None:
        """Quita del índice los archivos que ya no existen, y su análisis de la caché."""
        with self._store.write() as db:
            db.executemany("DELETE FROM file_index WHERE host_path = ?", [(path,) for path in host_paths])
            db.executemany("DELETE FROM analysis_cache WHERE host_path = ?", [(path,) for path in host_paths])

    # --- Caché de análisis -------------------------------------------------

    def cached_analysis(self, host_path: str, stat: FileStat) -> Optional[dict[str, Any]]:
        """El análisis guardado, si el archivo sigue teniendo el mismo tamaño y fecha."""
        with self._store.read() as db:
            row = db.execute("SELECT * FROM analysis_cache WHERE host_path = ? AND size = ? AND mtime_ns = ?",
                             (host_path, *stat)).fetchone()
        return json.loads(row["result"]) if row else None

    def cached_analyses(self, host_paths: Iterable[str]) -> dict[str, dict[str, Any]]:
        """Último análisis guardado de cada ruta, sin comprobar si el archivo ha cambiado."""
        paths = list(dict.fromkeys(host_paths))
        results: dict[str, dict[str, Any]] = {}
        with self._store.read() as db:
            for start in range(0, len(paths), 500):
                chunk = paths[start:start + 500]
                placeholders = ", ".join("?" for _ in chunk)
                for row in db.execute(f"SELECT host_path, result FROM analysis_cache "
                                      f"WHERE host_path IN ({placeholders})", chunk):
                    results[row["host_path"]] = json.loads(row["result"])
        return results

    def save_analysis(self, host_path: str, stat: FileStat, result: dict[str, Any]) -> None:
        with self._store.write() as db:
            db.execute(
                "INSERT INTO analysis_cache (host_path, size, mtime_ns, result, analyzed_at) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT (host_path) DO UPDATE SET size = excluded.size, "
                "mtime_ns = excluded.mtime_ns, result = excluded.result, analyzed_at = excluded.analyzed_at",
                (host_path, *stat, json.dumps(result, ensure_ascii=False), _now()))

    # --- Listas y canciones ------------------------------------------------

    def save_tracklist(self, job_id: str, list_idx: int, name: str, file_name: str,
                       sheet_name: Optional[str], mapping: dict[str, Any], ignored_rows: int,
                       tracks: Iterable[dict[str, Any]], kind: str = "table") -> None:
        """Guarda una lista y sus canciones, todas en estado pendiente."""
        with self._store.write() as db:
            db.execute("INSERT INTO tracklists (job_id, list_idx, name, file_name, sheet_name, mapping, "
                       "ignored_rows, kind) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (job_id, list_idx, name, file_name, sheet_name, json.dumps(mapping), ignored_rows, kind))
            db.executemany(
                "INSERT INTO tracks (job_id, list_idx, position, artist, title, version, extra, state, "
                "manual_choice, source_path) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
                [(job_id, list_idx, track["position"], track["artist"], track["title"], track["version"],
                  json.dumps(track.get("extra", {}), ensure_ascii=False), track.get("manual_choice"),
                  track.get("source_path"))
                 for track in tracks])

    def list_tracklists(self, job_id: str) -> list[dict[str, Any]]:
        with self._store.read() as db:
            rows = db.execute("SELECT * FROM tracklists WHERE job_id = ? ORDER BY list_idx", (job_id,)).fetchall()
        lists = []
        for row in rows:
            item = dict(row)
            item["mapping"] = json.loads(item["mapping"])
            lists.append(item)
        return lists

    def save_candidates(self, job_id: str, list_idx: int, position: int,
                        candidates: Sequence[tuple[str, float, bool]], confidence: Optional[str]) -> None:
        """Sustituye los candidatos de una canción: (ruta, puntuación, aceptado), del mejor al peor."""
        with self._store.write() as db:
            db.execute("DELETE FROM track_candidates WHERE job_id = ? AND list_idx = ? AND position = ?",
                       (job_id, list_idx, position))
            db.executemany(
                "INSERT INTO track_candidates (job_id, list_idx, position, rank, host_path, score, accepted) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(job_id, list_idx, position, rank, path, score, int(accepted))
                 for rank, (path, score, accepted) in enumerate(candidates)])
            db.execute("UPDATE tracks SET confidence = ? WHERE job_id = ? AND list_idx = ? AND position = ?",
                       (confidence, job_id, list_idx, position))

    def candidates(self, job_id: str, list_idx: Optional[int] = None,
                   position: Optional[int] = None) -> dict[tuple[int, int], list[dict[str, Any]]]:
        """Candidatos agrupados por (lista, posición), del mejor al peor."""
        conditions, values = ["job_id = ?"], [job_id]
        if list_idx is not None:
            conditions.append("list_idx = ?")
            values.append(list_idx)
        if position is not None:
            conditions.append("position = ?")
            values.append(position)
        with self._store.read() as db:
            rows = db.execute(f"SELECT * FROM track_candidates WHERE {' AND '.join(conditions)} "
                              f"ORDER BY list_idx, position, rank", values).fetchall()
        grouped: dict[tuple[int, int], list[dict[str, Any]]] = {}
        for row in rows:
            grouped.setdefault((row["list_idx"], row["position"]), []).append(
                {"host_path": row["host_path"], "score": row["score"], "accepted": bool(row["accepted"])})
        return grouped

    def set_evaluation(self, job_id: str, list_idx: int, position: int, state: str, reason: str,
                       chosen_path: Optional[str]) -> None:
        with self._store.write() as db:
            db.execute("UPDATE tracks SET state = ?, reason = ?, chosen_path = ? "
                       "WHERE job_id = ? AND list_idx = ? AND position = ?",
                       (state, reason, chosen_path, job_id, list_idx, position))

    def set_located(self, job_id: str, tracks: Iterable[dict[str, Any]]) -> None:
        """Guarda el archivo encontrado de cada canción de una playlist, y su artista y título."""
        with self._store.write() as db:
            db.executemany("UPDATE tracks SET located_path = ?, artist = ?, title = ?, version = ? "
                           "WHERE job_id = ? AND list_idx = ? AND position = ?",
                           [(t["located_path"], t["artist"], t["title"], t["version"], job_id, t["list_idx"],
                             t["position"]) for t in tracks])

    def set_confidence(self, job_id: str, list_idx: int, position: int, confidence: Optional[str]) -> None:
        with self._store.write() as db:
            db.execute("UPDATE tracks SET confidence = ? WHERE job_id = ? AND list_idx = ? AND position = ?",
                       (confidence, job_id, list_idx, position))

    def set_manual_choice(self, job_id: str, list_idx: int, position: int, choice: Optional[str]) -> bool:
        with self._store.write() as db:
            cursor = db.execute("UPDATE tracks SET manual_choice = ? WHERE job_id = ? AND list_idx = ? "
                                "AND position = ?", (choice, job_id, list_idx, position))
        return cursor.rowcount > 0

    def list_tracks(self, job_id: str, list_idx: Optional[int] = None, states: Sequence[str] = (),
                    review: Optional[bool] = None, offset: int = 0,
                    limit: Optional[int] = None, outcomes: Sequence[str] = ()) -> tuple[list[dict[str, Any]], int]:
        """Canciones en el orden de sus listas, filtradas, y el total que cumple el filtro."""
        conditions, values = ["job_id = ?"], [job_id]
        if list_idx is not None:
            conditions.append("list_idx = ?")
            values.append(list_idx)
        if states:
            conditions.append(f"state IN ({', '.join('?' for _ in states)})")
            values.extend(states)
        if outcomes:
            conditions.append(f"{_OUTCOME} IN ({', '.join('?' for _ in outcomes)})")
            values.extend(outcomes)
        if review is not None:
            # Dudosas: confianza "review" y sin una elección manual que la resuelva
            condition = "(confidence = 'review' AND manual_choice IS NULL)"
            conditions.append(condition if review else f"NOT {condition}")
        where = " AND ".join(conditions)
        with self._store.read() as db:
            total = db.execute(f"SELECT COUNT(*) FROM tracks WHERE {where}", values).fetchone()[0]
            rows = db.execute(f"{_SELECT_TRACKS} WHERE {where} ORDER BY list_idx, position LIMIT ? OFFSET ?",
                              (*values, -1 if limit is None else limit, offset)).fetchall()
        return [_track_from_row(row) for row in rows], total

    def get_track(self, job_id: str, list_idx: int, position: int) -> Optional[dict[str, Any]]:
        with self._store.read() as db:
            row = db.execute(f"{_SELECT_TRACKS} WHERE job_id = ? AND list_idx = ? AND position = ?",
                             (job_id, list_idx, position)).fetchone()
        return _track_from_row(row) if row else None

    def state_counts(self, job_id: str) -> dict[str, int]:
        """Recuento por estado y de dudosas, con el formato de `counts` de los trabajos."""
        counts = {"optimal": 0, "low_quality": 0, "not_found": 0, "pending": 0, "review": 0}
        with self._store.read() as db:
            for row in db.execute("SELECT state, COUNT(*) AS total FROM tracks WHERE job_id = ? GROUP BY state",
                                  (job_id,)):
                counts[row["state"]] = row["total"]
            counts["review"] = db.execute(
                "SELECT COUNT(*) FROM tracks WHERE job_id = ? AND confidence = 'review' "
                "AND manual_choice IS NULL", (job_id,)).fetchone()[0]
        return counts


def _track_from_row(row) -> dict[str, Any]:
    track = dict(row)
    track["extra"] = json.loads(track["extra"])
    track["review"] = track["confidence"] == "review" and track["manual_choice"] is None
    return track
