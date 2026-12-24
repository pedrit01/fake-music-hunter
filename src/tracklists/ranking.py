"""
Elección de la mejor copia de una canción y su estado de calidad.

El orden de los criterios es el que pidió el usuario: primero la calidad
real (la clasificación), después el formato sin pérdida, después el bitrate
y la frecuencia de corte y, por último, la duración.
"""

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Optional

from src.config import CLASS_ERROR, CLASS_FAKE, CLASS_LEGITIMATE, CLASS_SUSPICIOUS

STATE_OPTIMAL = "optimal"
STATE_LOW_QUALITY = "low_quality"
STATE_NOT_FOUND = "not_found"
STATE_PENDING = "pending"          # hay copias sin analizar (búsqueda cancelada)
STATES = (STATE_OPTIMAL, STATE_LOW_QUALITY, STATE_NOT_FOUND, STATE_PENDING)

# Elección manual "ninguna copia es esta canción"
MANUAL_NONE = "none"

# Un MP3 es óptimo a partir de este bitrate (bps)
OPTIMAL_MP3_BITRATE = 320_000

# Diferencia de duración (segundos) hasta la que dos copias son la misma versión.
# En la colección real, por encima solo había versiones recortadas de
# recopilatorio, radio edits y otros remixes con el mismo título
SAME_VERSION_SECONDS = 10

LOSSLESS_FORMATS = {".wav", ".flac"}
_CLASSIFICATION_RANK = {CLASS_LEGITIMATE: 0, CLASS_SUSPICIOUS: 1, CLASS_FAKE: 2, CLASS_ERROR: 3}
_FORMAT_NAMES = {".wav": "WAV", ".flac": "FLAC", ".mp3": "MP3"}


@dataclass(frozen=True)
class Copy:
    """Una copia candidata con los datos de su análisis (None si aún no se ha analizado)."""

    host_path: str
    analysis: Optional[dict[str, Any]] = None

    @property
    def format(self) -> str:
        if self.analysis and self.analysis.get("format"):
            return str(self.analysis["format"]).lower()
        return PurePosixPath(self.host_path).suffix.lower()

    @property
    def classification(self) -> str:
        return (self.analysis or {}).get("classification") or CLASS_ERROR

    @property
    def lossless(self) -> bool:
        return self.format in LOSSLESS_FORMATS

    def number(self, key: str) -> float:
        value = (self.analysis or {}).get(key)
        return float(value) if isinstance(value, (int, float)) else 0.0


@dataclass(frozen=True)
class Evaluation:
    state: str
    reason: str
    chosen: Optional[Copy]


def sort_key(copy: Copy) -> tuple:
    """De mejor a peor: clasificación, sin pérdida, bitrate (MP3), corte, duración y ruta."""
    return (
        _CLASSIFICATION_RANK.get(copy.classification, len(_CLASSIFICATION_RANK)),
        0 if copy.lossless else 1,
        0.0 if copy.lossless else -copy.number("bitrate"),
        -copy.number("cutoff_frequency"),
        -copy.number("duration"),
        copy.host_path,
    )


def best_copy(copies: list[Copy]) -> Optional[Copy]:
    return min(copies, key=sort_key) if copies else None


def evaluate(accepted: list[Copy], candidates: list[Copy], manual_choice: Optional[str] = None) -> Evaluation:
    """Estado de una canción.

    Args:
        accepted: copias que se consideran la canción; entre ellas se elige.
        candidates: todos los candidatos, para validar una elección manual.
        manual_choice: ruta elegida por el usuario, MANUAL_NONE o None (automática).
    """
    if manual_choice == MANUAL_NONE:
        return Evaluation(STATE_NOT_FOUND, "Ninguna copia es esta canción", None)

    by_path = {copy.host_path: copy for copy in candidates}
    if manual_choice and manual_choice in by_path:
        chosen: Optional[Copy] = by_path[manual_choice]
    else:
        if not accepted:
            reason = "No encontrada (hay títulos parecidos para revisar)" if candidates else "No encontrada"
            return Evaluation(STATE_NOT_FOUND, reason, None)
        if any(copy.analysis is None for copy in accepted):
            return Evaluation(STATE_PENDING, "Sin analizar", None)
        chosen = best_copy(accepted)

    if chosen.analysis is None:
        return Evaluation(STATE_PENDING, "Sin analizar", chosen)
    state, reason = quality_of(chosen, all_fake=all(copy.classification == CLASS_FAKE for copy in accepted))
    return Evaluation(state, reason, chosen)


def evaluate_playlist_track(source: Copy, alternatives: list[Copy], candidates: list[Copy],
                            manual_choice: Optional[str] = None, sure: bool = True) -> Evaluation:
    """Estado de una canción de una playlist, que ya usa el archivo `source`.

    Se conserva ese archivo salvo que otra copia mejore de verdad su calidad:
    cambiarlo por otro equivalente haría perder al usuario sus CUE en Traktor.

    Args:
        alternatives: otras copias aceptadas de la misma canción.
        sure: si la coincidencia de las alternativas es segura. Si es dudosa, o
            la copia mejor dura distinto, el archivo no se cambia hasta que el
            usuario elija.
    """
    if manual_choice and manual_choice != MANUAL_NONE:
        return evaluate([source, *alternatives], candidates, manual_choice)
    if any(copy.analysis is None for copy in [source, *alternatives]):
        return Evaluation(STATE_PENDING, "Sin analizar", source)
    better = [copy for copy in alternatives if improves(copy, source) and same_length(copy, source)] if sure else []
    chosen = best_copy(better) or source
    state, reason = quality_of(chosen)
    return Evaluation(state, reason, chosen)


def same_length(copy: Copy, source: Copy) -> bool:
    """Si las dos copias duran lo mismo. Sin alguna de las duraciones no se puede asegurar."""
    durations = copy.number("duration"), source.number("duration")
    return all(durations) and abs(durations[0] - durations[1]) <= SAME_VERSION_SECONDS


def improves(copy: Copy, source: Copy) -> bool:
    """Si merece la pena cambiar el archivo de una playlist por esta copia."""
    if copy.analysis is None or source.analysis is None or quality_of(source)[0] == STATE_OPTIMAL:
        return False
    if quality_of(copy)[0] == STATE_OPTIMAL:
        return True
    if source.classification == CLASS_FAKE:
        return copy.classification in (CLASS_LEGITIMATE, CLASS_SUSPICIOUS)
    if source.classification == CLASS_ERROR:
        return copy.classification == CLASS_LEGITIMATE
    # Dos MP3 legítimos por debajo de 320 kbps
    return (source.classification == copy.classification == CLASS_LEGITIMATE
            and copy.number("bitrate") > source.number("bitrate"))


def quality_of(copy: Copy, all_fake: bool = False) -> tuple[str, str]:
    """(estado, motivo) de una copia concreta."""
    classification = copy.classification
    format_name = _FORMAT_NAMES.get(copy.format, copy.format.lstrip(".").upper())
    if classification == CLASS_ERROR:
        return STATE_LOW_QUALITY, "No se ha podido analizar"
    if classification == CLASS_FAKE:
        return STATE_LOW_QUALITY, "Solo copias fake" if all_fake else f"{format_name} fake"
    if classification == CLASS_SUSPICIOUS:
        return STATE_LOW_QUALITY, "La mejor copia es sospechosa"
    if not copy.lossless:
        bitrate = copy.number("bitrate")
        if bitrate < OPTIMAL_MP3_BITRATE:
            kbps = round(bitrate / 1000) if bitrate else None
            return STATE_LOW_QUALITY, f"{format_name} de {kbps} kbps" if kbps else f"{format_name} sin bitrate"
    return STATE_OPTIMAL, f"{format_name} legítimo"
