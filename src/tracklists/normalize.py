"""
Normalización de nombres de canciones y archivos.

Todo lo que compara textos pasa por aquí, para que una lista y un nombre de
archivo escritos de forma distinta ("Tha Playah & DJ Mad Dog" frente a
"tha_playah_and_dj_mad_dog") acaben en las mismas palabras.
"""

import re
import unicodedata
from dataclasses import dataclass

# Apóstrofos y acentos sueltos: se quitan sin dejar espacio ("When You’re" → "when youre")
_APOSTROPHES = re.compile(r"[’'´`‘]")
# "Livin’", "Rockin'": la g que se come el apóstrofo, para que coincida con "Living"
_DROPPED_G = re.compile(r"(?<=[a-z]in)[’'´`‘](?![a-z])")
_NOT_ALNUM = re.compile(r"[^0-9a-z]+")

# Palabras que convierten un paréntesis en una versión de la canción
VERSION_KEYWORDS = {
    "remix", "mix", "edit", "bootleg", "vip", "dub", "rework", "refix", "remake",
    "version", "remaster", "remastered", "extended", "radio", "instrumental",
    "acapella", "cut", "rmst", "interpretation", "remode", "reprise", "mashup", "flip", "rmk",
}

# Indicaciones que no cambian la canción: "Original Mix", "Extended", "Remastered"…
NEUTRAL_VERSION_WORDS = {
    "original", "mix", "extended", "radio", "edit", "remaster", "remastered", "rmst",
    "version", "vinyl", "clean", "explicit", "digital", "full", "length", "long", "short",
    "cut", "club", "the",
}

# Palabras genéricas que no identifican una versión con nombre: "DJ Mad Dog Mix"
# y "DJ Mad Dog Remix" son la misma versión
_GENERIC_VERSION_WORDS = {"remix", "mix", "edit"}

# Palabras que, sueltas en un nombre de archivo sin paréntesis, delatan un remix
NAMED_VERSION_MARKERS = {"remix", "bootleg", "vip", "dub", "rework", "refix", "remake", "instrumental",
                         "interpretation", "remode", "mashup", "rmk"}

# Separadores de artistas sobre texto ya normalizado ("&" ya es "and")
_ARTIST_SEPARATORS = re.compile(r"\b(?:feat|ft|featuring|and|vs|versus|presents|pres|with)\b")

# Palabras que no identifican nada dentro de una versión: "Outblast & Angerfist Remix"
_FILLER_WORDS = {"and", "of", "the", "by", "feat", "ft", "vs", "de", "la", "el", "del", "a"}

# Final de una parte del nombre que indica que esa parte es una versión
_LOOSE_VERSION_ENDINGS = {"remix", "mix", "edit", "bootleg", "vip", "dub", "rework", "refix"}

_YEAR = re.compile(r"^(?:19|20)\d\d$")

# Prefijos de pista y de cara al principio del nombre: "101_", "05. ", "10 - ",
# "B2. ", "B. ", "cd2 - "
_TRACK_PREFIX = re.compile(
    r"^\s*(?:"
    r"cd\s*\d+\s*[-_. ]+"
    r"|\d{1,3}[-_.\s]+"
    r"|[a-d]\d{1,2}[.)]?[-_\s]+"
    r"|[a-d][.)]\s*"
    r")",
    re.IGNORECASE,
)
# Sufijo de copia del Finder o del navegador: "Título (2)"
_COPY_SUFFIX = re.compile(r"\s*\(\d{1,2}\)\s*$")
# Grupos entre paréntesis o corchetes
_GROUP = re.compile(r"\(([^()]*)\)|\[([^\[\]]*)\]")
# Grupos al final de un título: "Heroes (DJ Juanma Remix)"
_TRAILING_GROUP = re.compile(r"\s*(?:\(([^()]*)\)|\[([^\[\]]*)\])\s*$")
# Separador artista/título en nombres de archivo
_SEGMENT_SEPARATOR = re.compile(r"\s+[-–—]\s+|_-_|\s[-–—]|[-–—]\s")


def fold(text: str) -> str:
    """Minúsculas, sin tildes ni signos, con un solo espacio entre palabras.

    "Livin’" se escribe "living", como en la mayoría de los nombres de archivo.

    `rmx` se escribe como `remix` y `&` como `and`, para que las formas
    habituales de escribir lo mismo coincidan.
    """
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", str(text))
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    lowered = _DROPPED_G.sub("g", without_accents.lower())
    lowered = _APOSTROPHES.sub("", lowered).replace("&", " and ")
    words = _NOT_ALNUM.sub(" ", lowered).split()
    return " ".join("remix" if word in ("rmx", "remixed") else word for word in words)


def words(text: str) -> list[str]:
    return fold(text).split()


@dataclass(frozen=True)
class Version:
    """Versión de una canción tal como aparece en una lista o en un archivo."""

    text: str
    neutral: bool              # "Original Mix", "Remastered"… no cambian la canción
    key: frozenset[str]        # palabras que identifican una versión con nombre


NO_VERSION = Version(text="", neutral=True, key=frozenset())


def classify_version(text: str) -> Version:
    """Decide si una versión cambia la canción y con qué palabras se reconoce.

    "Angerfist Remix" → con nombre, clave {angerfist}.
    "Original Mix (2019 Remaster)" → neutra.
    """
    version_words = words(text)
    if not version_words:
        return NO_VERSION
    neutral = all(word in NEUTRAL_VERSION_WORDS or _YEAR.match(word) for word in version_words)
    if neutral:
        return Version(text=text.strip(), neutral=True, key=frozenset())
    key = {word for word in version_words
           if word not in NEUTRAL_VERSION_WORDS and word not in _GENERIC_VERSION_WORDS
           and word not in _FILLER_WORDS and not _YEAR.match(word)}
    # "Remix" o "VIP" a secas: la propia palabra es la clave
    if not key:
        key = set(version_words) - NEUTRAL_VERSION_WORDS or set(version_words)
    return Version(text=text.strip(), neutral=False, key=frozenset(key))


def is_version_text(text: str) -> bool:
    """Un paréntesis es una versión si contiene alguna palabra de versión.

    "(Masters of Hardcore Anthem 2007)" o "(Nothing Originality)" no lo son:
    son anotaciones que no cambian la canción.
    """
    return any(word in VERSION_KEYWORDS for word in words(text))


def split_title_version(title: str) -> tuple[str, str]:
    """Separa los paréntesis o corchetes del final de un título.

    "Heroes (DJ Juanma Remix)" → ("Heroes", "DJ Juanma Remix").
    Si hay varios grupos al final, la versión los une con un espacio.
    """
    remaining = (title or "").strip()
    groups: list[str] = []
    while True:
        match = _TRAILING_GROUP.search(remaining)
        if not match or match.start() == 0:
            break
        groups.insert(0, (match.group(1) or match.group(2) or "").strip())
        remaining = remaining[:match.start()].rstrip()
    return remaining, " ".join(group for group in groups if group)


def split_artists(text: str) -> list[str]:
    """Nombres de artista de un texto, normalizados.

    "Tha Playah & DJ Mad Dog" → ["tha playah", "dj mad dog"]. Se incluye
    también el texto completo, por si el "&" forma parte del nombre.
    """
    folded_full = fold(text)
    if not folded_full:
        return []
    names = []
    for chunk in str(text).split(","):
        for part in _ARTIST_SEPARATORS.split(fold(chunk)):
            part = part.strip()
            if part and part not in names:
                names.append(part)
    if folded_full not in names:
        names.append(folded_full)
    return names


def strip_track_prefix(stem: str) -> str:
    """Quita números de pista y de cara del principio de un nombre de archivo."""
    stripped = _TRACK_PREFIX.sub("", stem, count=1)
    # Si el "prefijo" era todo el nombre (un tema llamado "1999"), no se quita
    return stripped if stripped.strip(" -_.") else stem


@dataclass(frozen=True)
class ParsedName:
    """Lo que se sabe de un archivo por su nombre."""

    words: frozenset[str]          # todas las palabras del nombre, sin pista ni copia
    segments: tuple[str, ...]      # partes separadas por " - ", sin versiones, normalizadas
    versions: tuple[Version, ...]  # versiones entre paréntesis o corchetes
    loose_markers: frozenset[str]  # "remix", "vip"… fuera de paréntesis


def parse_file_name(stem: str) -> ParsedName:
    """Analiza el nombre de un archivo, sin extensión.

    "101_the_stunned_guys_-_raise_cain_(masters_of_hardcore_anthem_2007)" →
    segmentos ("the stunned guys", "raise cain"), sin versiones (el paréntesis
    es una anotación).
    """
    name = _COPY_SUFFIX.sub("", strip_track_prefix(stem.replace("_", " ").strip()))
    # Con guiones bajos, "_-_" ya se ha convertido en " - "

    versions = []
    for match in _GROUP.finditer(name):
        group_text = (match.group(1) or match.group(2) or "").strip()
        if is_version_text(group_text):
            versions.append(classify_version(group_text))
    without_groups = _GROUP.sub(" ", name)

    segments = [fold(segment) for segment in _SEGMENT_SEPARATOR.split(without_groups)]
    segments = [segment for segment in segments if segment and not _is_side_token(segment)]
    # "damage inc - Turn around - The Viper remix": con tres partes o más, una
    # última parte que acaba en "remix", "mix"… es la versión, no el título
    if len(segments) >= 3 and segments[-1].split()[-1] in _LOOSE_VERSION_ENDINGS:
        versions.append(classify_version(segments.pop()))

    # Las palabras salen del nombre original: quitar el prefijo de pista
    # perdería el "4" de "4 Strings - Take Me Away"
    original = _COPY_SUFFIX.sub("", stem.replace("_", " "))
    all_words = frozenset(word for word in fold(original).split() if not _is_side_token(word))
    loose = frozenset(word for word in fold(without_groups).split() if word in NAMED_VERSION_MARKERS)
    return ParsedName(words=all_words, segments=tuple(segments), versions=tuple(versions),
                      loose_markers=loose)


def _is_side_token(word: str) -> bool:
    """Indicadores de cara de vinilo sueltos en el nombre: "a1", "b2"."""
    return len(word) <= 3 and word[0] in "abcd" and word[1:].isdigit()
