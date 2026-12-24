"""
Ejecución de trabajos de análisis en segundo plano.

El análisis consume mucha CPU, así que cada archivo se manda a un pool de
procesos (compartido por todos los trabajos). El bucle de eventos solo
coordina: envía archivos, guarda resultados y avisa a quien esté
escuchando el progreso.

Un trabajo ejecuta una "obra": una corrutina que recibe un JobContext con
lo que necesita (analizar archivos, publicar el progreso, saber si se ha
cancelado). El análisis de carpetas y subidas es una obra; la búsqueda de
listas es otra (tracklist_jobs.py).
"""

import asyncio
import logging
import shutil
from concurrent.futures import Executor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable, Iterable, Optional

from src.core.result import AnalysisResult
from src.core.service import analyze_file
from src.web.store import (
    STATUS_CANCELLED, STATUS_COMPLETED, STATUS_FAILED, JobStore, empty_counts,
)

logger = logging.getLogger(__name__)

# Firma de la función que analiza un archivo (inyectable en los tests)
AnalyzeFunction = Callable[[Path, Optional[str]], AnalysisResult]


@dataclass
class FileToAnalyze:
    path: Path               # ruta real en disco
    display_path: str        # ruta que verá el usuario


# Lo que recibe analyze_many por cada archivo analizado: (archivo, resultado)
OnResult = Callable[["FileToAnalyze", dict[str, Any]], None]


@dataclass
class JobEvent:
    """Aviso que reciben los suscriptores de un trabajo (vía SSE)."""

    name: str                # "progress" o "done"
    job: dict[str, Any]
    last_result: Optional[dict[str, Any]] = None


class JobContext:
    """Lo que una obra puede hacer con su trabajo."""

    def __init__(self, manager: "JobManager", job_id: str):
        self._manager = manager
        self.job_id = job_id
        self.store = manager.store

    def is_cancelled(self) -> bool:
        return self.job_id in self._manager.cancel_requested

    def publish(self, last_result: Optional[dict[str, Any]] = None) -> None:
        self._manager.publish(self.job_id, "progress", last_result=last_result)

    async def analyze_many(self, files: Iterable[FileToAnalyze], on_result: OnResult) -> None:
        """Analiza los archivos en el pool, unos pocos a la vez.

        Llama a `on_result` según van llegando los resultados. Si se cancela
        el trabajo deja de mandar archivos y espera a los que ya están en marcha.
        """
        loop = asyncio.get_running_loop()
        pending = iter(files)
        in_flight: dict[asyncio.Future, FileToAnalyze] = {}

        while True:
            while not self.is_cancelled() and len(in_flight) < self._manager.max_in_flight:
                next_file = next(pending, None)
                if next_file is None:
                    break
                future = loop.run_in_executor(self._manager.executor, self._manager.analyze,
                                              next_file.path, next_file.display_path)
                in_flight[future] = next_file

            if not in_flight:
                return

            finished, _ = await asyncio.wait(in_flight, return_when=asyncio.FIRST_COMPLETED)
            for future in finished:
                file = in_flight.pop(future)
                on_result(file, future.result().to_dict())


# Una obra: lo que hace un trabajo, con su contexto
Work = Callable[[JobContext], Awaitable[None]]


class JobManager:
    def __init__(self, store: JobStore, executor: Executor, max_in_flight: int,
                 analyze: AnalyzeFunction = analyze_file):
        """
        Args:
            store: Persistencia de trabajos y resultados.
            executor: Pool donde se ejecuta el análisis de cada archivo.
            max_in_flight: Archivos de un mismo trabajo analizándose a la vez.
                Mandarlos poco a poco (y no todos de golpe) permite que la
                cancelación sea inmediata.
            analyze: Función de análisis; los tests la sustituyen.
        """
        self.store = store
        self.executor = executor
        self.max_in_flight = max_in_flight
        self.analyze = analyze
        self.cancel_requested: set[str] = set()
        self._tasks: dict[str, asyncio.Task] = {}
        self._subscribers: dict[str, set[asyncio.Queue]] = {}

    # --- API pública ------------------------------------------------------

    def start(self, job_id: str, list_files: Callable[[], Iterable[FileToAnalyze]],
              cleanup_dir: Optional[Path] = None) -> None:
        """Lanza un trabajo ya creado en el store.

        Args:
            list_files: Devuelve los archivos a analizar. Se llama en un hilo
                aparte, porque recorrer una biblioteca grande puede tardar.
            cleanup_dir: Carpeta que se borra al terminar (archivos subidos).
        """
        async def analyze_files(context: JobContext) -> None:
            files = await asyncio.to_thread(lambda: list(list_files()))
            context.store.start_job(job_id, total=len(files))
            context.publish()
            await _analyze_and_store(context, files)

        self.start_work(job_id, analyze_files, cleanup_dir)

    def start_work(self, job_id: str, work: Work, cleanup_dir: Optional[Path] = None) -> None:
        """Lanza una obra cualquiera sobre un trabajo ya creado en el store.

        La obra no tiene que marcar el final: el gestor lo deja completado,
        cancelado o fallido según cómo termine.
        """
        task = asyncio.create_task(self._run(job_id, work, cleanup_dir))
        self._tasks[job_id] = task
        task.add_done_callback(lambda _: self._tasks.pop(job_id, None))

    def is_active(self, job_id: str) -> bool:
        return job_id in self._tasks

    def cancel(self, job_id: str) -> None:
        """Pide parar un trabajo. Los archivos que ya se están analizando terminan."""
        self.cancel_requested.add(job_id)

    def subscribe(self, job_id: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._subscribers.setdefault(job_id, set()).add(queue)
        return queue

    def unsubscribe(self, job_id: str, queue: asyncio.Queue) -> None:
        subscribers = self._subscribers.get(job_id)
        if subscribers is not None:
            subscribers.discard(queue)
            if not subscribers:
                del self._subscribers[job_id]

    async def shutdown(self) -> None:
        """Cancela los trabajos en curso (al parar el servicio)."""
        for task in list(self._tasks.values()):
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)

    # --- Ejecución --------------------------------------------------------

    async def _run(self, job_id: str, work: Work, cleanup_dir: Optional[Path]) -> None:
        try:
            await work(JobContext(self, job_id))
            final_status = STATUS_CANCELLED if job_id in self.cancel_requested else STATUS_COMPLETED
            self.store.finish_job(job_id, final_status)
        except asyncio.CancelledError:
            self.store.finish_job(job_id, STATUS_FAILED, "El servicio se detuvo durante el análisis")
            raise
        except Exception as error:
            logger.exception("El trabajo %s ha fallado", job_id)
            self.store.finish_job(job_id, STATUS_FAILED, str(error))
        finally:
            self.cancel_requested.discard(job_id)
            if cleanup_dir is not None:
                shutil.rmtree(cleanup_dir, ignore_errors=True)
            self.publish(job_id, "done")

    def publish(self, job_id: str, name: str, last_result: Optional[dict] = None) -> None:
        subscribers = self._subscribers.get(job_id)
        if not subscribers:
            return
        event = JobEvent(name=name, job=self.store.get_job(job_id), last_result=last_result)
        for queue in subscribers:
            queue.put_nowait(event)


async def _analyze_and_store(context: JobContext, files: list[FileToAnalyze]) -> None:
    """Obra de análisis: guarda cada resultado en `results` según llega."""
    processed = 0
    counts = empty_counts()

    def store_result(_: FileToAnalyze, result: dict[str, Any]) -> None:
        nonlocal processed
        processed += 1
        counts[result["classification"]] = counts.get(result["classification"], 0) + 1
        context.store.add_result(context.job_id, processed, result, processed, counts)
        context.publish(last_result=result)

    await context.analyze_many(files, store_result)
