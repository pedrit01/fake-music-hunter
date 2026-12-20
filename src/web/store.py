"""
Persistencia de trabajos y resultados en SQLite.

Guardamos cada resultado en cuanto llega, para poder consultarlo mientras
el trabajo sigue en marcha y no perderlo si el servicio se cae.
"""

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence, Union

from src.config import CLASS_ERROR, CLASS_FAKE, CLASS_LEGITIMATE, CLASS_SUSPICIOUS

# Estados de un trabajo
STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"
STATUS_CANCELLED = "cancelled"

ACTIVE_STATUSES = (STATUS_QUEUED, STATUS_RUNNING)
FINISHED_STATUSES = (STATUS_COMPLETED, STATUS_FAILED, STATUS_CANCELLED)

# Origen de los archivos de un trabajo
SOURCE_LIBRARY = "library"
SOURCE_UPLOAD = "upload"
SOURCE_TRACKLIST = "tracklist"

INTERRUPTED_REASON = "Interrumpido por un reinicio del servicio"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id          TEXT PRIMARY KEY,
    source      TEXT NOT NULL,
    params      TEXT NOT NULL,
    status      TEXT NOT NULL,
    total       INTEGER NOT NULL DEFAULT 0,
    processed   INTEGER NOT NULL DEFAULT 0,
    counts      TEXT NOT NULL,
    error       TEXT,
    created_at  TEXT NOT NULL,
    finished_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_jobs_created_at ON jobs (created_at);

CREATE TABLE IF NOT EXISTS results (
    job_id         TEXT NOT NULL REFERENCES jobs (id) ON DELETE CASCADE,
    idx            INTEGER NOT NULL,
    classification TEXT NOT NULL,
    format         TEXT NOT NULL,
    file_name      TEXT NOT NULL,
    data           TEXT NOT NULL,
    PRIMARY KEY (job_id, idx)
);

CREATE INDEX IF NOT EXISTS idx_results_classification ON results (job_id, classification);

-- Carpetas del host que forman la biblioteca. Se guarda la ruta del host, no
-- la del contenedor, para que sigan valiendo si cambia FMH_HOST_ROOT.
CREATE TABLE IF NOT EXISTS library_folders (
    id         TEXT PRIMARY KEY,
    host_path  TEXT NOT NULL UNIQUE,
    name       TEXT NOT NULL,
    added_at   TEXT NOT NULL
);
"""


# Orden de los resultados: cada clave admitida se traduce a una expresión SQL
# fija, de modo que el texto que envía el cliente nunca llega a la consulta.
SEVERITY_ORDER_SQL = (
    f"CASE classification WHEN '{CLASS_FAKE}' THEN 0 WHEN '{CLASS_SUSPICIOUS}' THEN 1 "
    f"WHEN '{CLASS_ERROR}' THEN 2 ELSE 3 END"
)
RESULT_SORT_EXPRESSIONS = {
    "severity": SEVERITY_ORDER_SQL,
    "file_name": "file_name",
    "format": "format",
    "bitrate": "json_extract(data, '$.bitrate')",
    "cutoff_frequency": "json_extract(data, '$.cutoff_frequency')",
    "spectral_presence": "json_extract(data, '$.spectral_presence')",
}
SORT_ORDERS = ("asc", "desc")


class FolderAlreadyExists(ValueError):
    """La carpeta ya está en la biblioteca."""


def empty_counts() -> dict[str, int]:
    return {CLASS_LEGITIMATE: 0, CLASS_FAKE: 0, CLASS_SUSPICIOUS: 0, CLASS_ERROR: 0}


def new_job_id() -> str:
    return str(uuid.uuid4())


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobStore:
    """Acceso a la base de datos. Seguro para usar desde varios hilos."""

    def __init__(self, database_path: Path):
        database_path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(database_path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._lock = threading.Lock()

        with self._lock, self._connection:
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._connection.execute("PRAGMA journal_mode = WAL")
            self._connection.executescript(_SCHEMA)
            self._migrate()

    def _migrate(self) -> None:
        """Cambios en tablas que ya existen en bases creadas por versiones anteriores.

        CREATE TABLE IF NOT EXISTS no añade columnas a una tabla existente,
        así que cada columna nueva se añade aquí si falta.
        """
        job_columns = {row["name"] for row in self._connection.execute("PRAGMA table_info(jobs)")}
        if "phase" not in job_columns:
            # Fase de las búsquedas de listas ("indexing", "matching"…); nula en los análisis
            self._connection.execute("ALTER TABLE jobs ADD COLUMN phase TEXT")

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """Conexión dentro de una transacción, para otros módulos de persistencia."""
        with self._lock, self._connection:
            yield self._connection

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            yield self._connection

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    # --- Trabajos -------------------------------------------------------

    def create_job(self, source: str, params: dict[str, Any],
                   job_id: Optional[str] = None,
                   counts: Optional[dict[str, int]] = None) -> dict[str, Any]:
        """Crea un trabajo en estado 'queued'.

        Se puede pasar el id cuando hace falta conocerlo antes (p. ej. para
        nombrar la carpeta de los archivos subidos).
        """
        job_id = job_id or new_job_id()
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO jobs (id, source, params, status, counts, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (job_id, source, json.dumps(params), STATUS_QUEUED,
                 json.dumps(counts if counts is not None else empty_counts()), _now()),
            )
        return self.get_job(job_id)

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            row = self._connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return _job_from_row(row) if row else None

    def list_jobs(self, offset: int = 0, limit: int = 50) -> tuple[list[dict[str, Any]], int]:
        """Devuelve una página de trabajos (los más recientes primero) y el total."""
        with self._lock:
            rows = self._connection.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ? OFFSET ?", (limit, offset)
            ).fetchall()
            total = self._connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        return [_job_from_row(row) for row in rows], total

    def start_job(self, job_id: str, total: int) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "UPDATE jobs SET status = ?, total = ? WHERE id = ?",
                (STATUS_RUNNING, total, job_id),
            )

    def set_phase(self, job_id: str, phase: Optional[str]) -> None:
        with self._lock, self._connection:
            self._connection.execute("UPDATE jobs SET phase = ? WHERE id = ?", (phase, job_id))

    def update_progress(self, job_id: str, processed: int, counts: dict[str, int],
                        total: Optional[int] = None) -> None:
        """Progreso de un trabajo que no guarda resultados en `results` (búsquedas de listas)."""
        with self._lock, self._connection:
            if total is None:
                self._connection.execute("UPDATE jobs SET processed = ?, counts = ? WHERE id = ?",
                                         (processed, json.dumps(counts), job_id))
            else:
                self._connection.execute("UPDATE jobs SET processed = ?, counts = ?, total = ? WHERE id = ?",
                                         (processed, json.dumps(counts), total, job_id))

    def finish_job(self, job_id: str, status: str, error: Optional[str] = None) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "UPDATE jobs SET status = ?, error = ?, finished_at = ? WHERE id = ?",
                (status, error, _now(), job_id),
            )

    def mark_interrupted_jobs(self) -> int:
        """Marca como fallidos los trabajos que quedaron a medias.

        Se llama al arrancar: si un trabajo seguía activo, es que el servicio
        se paró mientras lo procesaba.
        """
        with self._lock, self._connection:
            cursor = self._connection.execute(
                f"UPDATE jobs SET status = ?, error = ?, finished_at = ? "
                f"WHERE status IN ({_placeholders(ACTIVE_STATUSES)})",
                (STATUS_FAILED, INTERRUPTED_REASON, _now(), *ACTIVE_STATUSES),
            )
        return cursor.rowcount

    def delete_jobs_finished_before(self, cutoff: datetime) -> list[str]:
        """Borra los trabajos terminados antes de la fecha dada y sus resultados."""
        with self._lock, self._connection:
            rows = self._connection.execute(
                f"SELECT id FROM jobs WHERE finished_at < ? "
                f"AND status IN ({_placeholders(FINISHED_STATUSES)})",
                (cutoff.isoformat(), *FINISHED_STATUSES),
            ).fetchall()
            job_ids = [row["id"] for row in rows]
            self._connection.executemany("DELETE FROM jobs WHERE id = ?", [(i,) for i in job_ids])
        return job_ids

    def delete_jobs_older_than(self, days: int) -> list[str]:
        return self.delete_jobs_finished_before(datetime.now(timezone.utc) - timedelta(days=days))

    # --- Resultados -----------------------------------------------------

    def add_result(self, job_id: str, idx: int, result: dict[str, Any],
                   processed: int, counts: dict[str, int]) -> None:
        """Guarda un resultado y actualiza el progreso del trabajo a la vez."""
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO results (job_id, idx, classification, format, file_name, data) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (job_id, idx, result["classification"], result["format"],
                 result["file_name"], json.dumps(result, ensure_ascii=False)),
            )
            self._connection.execute(
                "UPDATE jobs SET processed = ?, counts = ? WHERE id = ?",
                (processed, json.dumps(counts), job_id),
            )

    def list_results(self, job_id: str, classification: Union[str, Sequence[str], None] = None,
                     file_format: Optional[str] = None, search: Optional[str] = None,
                     offset: int = 0, limit: Optional[int] = None,
                     sort: Optional[str] = None, order: str = "asc") -> tuple[list[dict[str, Any]], int]:
        """
        Devuelve una página de resultados filtrados y el total que cumple el filtro.

        `classification` admite una clasificación o varias. Sin `sort`, los
        resultados salen en orden de llegada.
        """
        conditions = ["job_id = ?"]
        values: list[Any] = [job_id]
        classifications = [classification] if isinstance(classification, str) else list(classification or [])
        if classifications:
            conditions.append(f"classification IN ({_placeholders(classifications)})")
            values.extend(classifications)
        if file_format:
            conditions.append("format = ?")
            values.append(file_format)
        if search:
            conditions.append("file_name LIKE ?")
            values.append(f"%{search}%")
        where = " AND ".join(conditions)
        order_by = _results_order_by(sort, order)

        with self._lock:
            total = self._connection.execute(
                f"SELECT COUNT(*) FROM results WHERE {where}", values
            ).fetchone()[0]
            rows = self._connection.execute(
                f"SELECT data FROM results WHERE {where} ORDER BY {order_by} LIMIT ? OFFSET ?",
                (*values, -1 if limit is None else limit, offset),
            ).fetchall()
        return [json.loads(row["data"]) for row in rows], total


    # --- Carpetas de la biblioteca -------------------------------------

    def add_folder(self, host_path: str, name: str) -> dict[str, Any]:
        """Añade una carpeta a la biblioteca.

        Raises:
            FolderAlreadyExists: si ya hay una carpeta con esa ruta.
        """
        folder_id = new_job_id()
        try:
            with self._lock, self._connection:
                self._connection.execute(
                    "INSERT INTO library_folders (id, host_path, name, added_at) VALUES (?, ?, ?, ?)",
                    (folder_id, host_path, name, _now()),
                )
        except sqlite3.IntegrityError:
            raise FolderAlreadyExists(host_path)
        return self.get_folder(folder_id)

    def list_folders(self) -> list[dict[str, Any]]:
        """Carpetas de la biblioteca, por orden de alta."""
        with self._lock:
            rows = self._connection.execute(
                "SELECT * FROM library_folders ORDER BY added_at, host_path").fetchall()
        return [dict(row) for row in rows]

    def get_folder(self, folder_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM library_folders WHERE id = ?", (folder_id,)).fetchone()
        return dict(row) if row else None

    def remove_folder(self, folder_id: str) -> bool:
        """Quita una carpeta de la biblioteca. Devuelve False si no existía.

        Solo borra la fila: ni los archivos ni los trabajos hechos sobre ella.
        """
        with self._lock, self._connection:
            cursor = self._connection.execute("DELETE FROM library_folders WHERE id = ?", (folder_id,))
        return cursor.rowcount > 0


def _job_from_row(row: sqlite3.Row) -> dict[str, Any]:
    job = dict(row)
    job["params"] = json.loads(job["params"])
    job["counts"] = json.loads(job["counts"])
    return job


def _results_order_by(sort: Optional[str], order: str) -> str:
    """
    Construye el ORDER BY de los resultados.

    Los valores ausentes van siempre al final, y el desempate por nombre e
    índice hace el orden estable, para que la paginación no repita ni salte filas.
    """
    if sort is None:
        return "idx"
    if sort not in RESULT_SORT_EXPRESSIONS:
        raise ValueError(f"Orden no admitido: {sort}")
    if order not in SORT_ORDERS:
        raise ValueError(f"Sentido de orden no admitido: {order}")
    expression = RESULT_SORT_EXPRESSIONS[sort]
    return f"({expression}) IS NULL, {expression} {order.upper()}, file_name, idx"


def _placeholders(values: Sequence) -> str:
    return ", ".join("?" for _ in values)
