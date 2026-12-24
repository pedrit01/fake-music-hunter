"""
Coincidencia entre las canciones de una lista y los archivos de la biblioteca.

Para cada canción se buscan los archivos cuyo nombre (o etiqueta de título)
contiene las palabras del título y se puntúan por el parecido del título, la
presencia del artista y la versión. Los que tienen otra versión nunca se
aceptan: solo se ofrecen para elegirlos a mano si no hay ninguna copia de la
versión pedida. Los candidatos "aceptados" se consideran copias de la misma
canción; entre ellos elegirá ranking.py la de mejor calidad.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import PurePosixPath
from typing import Iterable, Optional

from src.tracklists.normalize import (NEUTRAL_VERSION_WORDS, NO_VERSION, VERSION_KEYWORDS, ParsedName,
                                      Version, classify_version, fold, is_version_text, parse_file_name,
                                      split_artists, split_title_version, words)

# Pesos de la puntuación (0–100)
TITLE_WEIGHT = 60
ARTIST_WEIGHT = 30
VERSION_WEIGHT = 10

# Parecido mínimo del título para que un archivo sea candidato
MIN_TITLE_SIMILARITY = 0.5
# Parecido del título a partir del cual un candidato es seguro
SURE_TITLE_SIMILARITY = 0.85
# Un candidato no aceptado a menos de estos puntos del mejor hace dudosa la canción
CLOSE_SCORE_MARGIN = 10
# Parecido mínimo entre la clave de versión de la lista y la del archivo
MIN_VERSION_OVERLAP = 0.75
# Candidatos que se guardan por canción, para que un título genérico ("Intro")
# no dispare cientos de análisis
MAX_CANDIDATES = 20
# Carpetas por encima del archivo que se miran para encontrar al artista
FOLDER_LEVELS = 2

# Palabras que no sirven para encontrar un título
_STOPWORDS = {"the", "a", "an", "of", "de", "la", "el", "los", "las", "y", "and", "to", "in", "on"}

_YEAR = re.compile(r"^(?:19|20)\d\d$")

# Palabras que se quitan del nombre al comparar títulos
_VERSION_NOISE = VERSION_KEYWORDS | NEUTRAL_VERSION_WORDS | {"and", "feat", "ft", "vs", "dj"}

CONFIDENCE_SURE = "sure"
CONFIDENCE_REVIEW = "review"


@dataclass(frozen=True)
class IndexedFile:
    """Un archivo de la biblioteca: su ruta en el Mac y, si las tiene, sus etiquetas."""

    host_path: str
    tag_artist: str = ""
    tag_title: str = ""


@dataclass(frozen=True)
class Candidate:
    host_path: str
    score: float
    title_similarity: float
    artist_found: bool
    version_exact: bool
    accepted: bool                 # se considera una copia de la canción
    matched_title: str = ""        # parte del nombre que más se parece al título
    other_artist: bool = False     # el archivo nombra a otro artista que el de la lista
    other_version: bool = False    # es otra versión: solo se ofrece para elegirla a mano


@dataclass
class TrackMatch:
    candidates: list[Candidate] = field(default_factory=list)   # del mejor al peor
    confidence: Optional[str] = None   # None si no hay candidatos
    trimmed: bool = False              # había más de MAX_CANDIDATES

    @property
    def accepted(self) -> list[Candidate]:
        return [candidate for candidate in self.candidates if candidate.accepted]


@dataclass(frozen=True)
class _Entry:
    """Un archivo ya analizado por su nombre, listo para comparar."""

    file: IndexedFile
    name: ParsedName
    title_texts: tuple[str, ...]   # partes del nombre y título de la etiqueta, normalizados
    context_words: frozenset[str]  # nombre, carpetas y etiquetas: donde se busca al artista
    versions: tuple[Version, ...]
    names_artist: bool             # el nombre o las etiquetas dicen de quién es


class FileMatcher:
    """Índice en memoria de los archivos de la biblioteca para buscar canciones."""

    def __init__(self, files: Iterable[IndexedFile]):
        self._entries: list[_Entry] = []
        self._postings: dict[str, set[int]] = {}
        for file in files:
            entry = _entry_for(file)
            entry_id = len(self._entries)
            self._entries.append(entry)
            for word in entry.name.words | set(words(file.tag_title)):
                self._postings.setdefault(word, set()).add(entry_id)

    def match(self, artist: str, title: str, version: str = "", exclude: Optional[str] = None) -> TrackMatch:
        """Candidatos de una canción.

        Args:
            exclude: archivo que no se tiene en cuenta (el que ya usa una
                playlist), para que su nombre no haga dudosas las otras copias.
        """
        core_title, title_version = split_title_version(title)
        list_version = _list_version(version or title_version)
        folded_title = fold(core_title)
        artists = [_artist_words(name) for name in split_artists(artist)]

        scored = []
        for entry in self._retrieve(folded_title):
            if entry.file.host_path == exclude:
                continue
            candidate = self._score(entry, folded_title, artists, list_version)
            if candidate is not None:
                scored.append(candidate)
        scored.sort(key=lambda candidate: (-candidate.score, candidate.host_path))

        # Las otras versiones solo se ofrecen si no hay ninguna copia de la pedida:
        # si la lista dice "I Kissed a Girl" y solo están sus remixes, que el
        # usuario elija; si está la original, los remixes sobran
        pool = [candidate for candidate in scored if not candidate.other_version]
        if not _accepted_paths(pool[:MAX_CANDIDATES], has_artist=bool(artists)):
            pool = scored

        trimmed = len(pool) > MAX_CANDIDATES
        pool = pool[:MAX_CANDIDATES]
        if not pool:
            return TrackMatch()

        accepted_paths = _accepted_paths(pool, has_artist=bool(artists))
        candidates = [_with_accepted(candidate, candidate.host_path in accepted_paths) for candidate in pool]
        confidence = _confidence(candidates, has_artist=bool(artists), trimmed=trimmed)
        return TrackMatch(candidates=candidates, confidence=confidence, trimmed=trimmed)

    def _retrieve(self, folded_title: str) -> list[_Entry]:
        """Archivos que contienen las palabras significativas del título.

        En títulos de tres palabras o más se tolera que falte una, por si el
        nombre del archivo la abrevia o la escribe de otra forma.
        """
        title_words = folded_title.split()
        significant = [word for word in title_words if word not in _STOPWORDS] or title_words
        if not significant:
            return []
        hits: Counter[int] = Counter()
        for word in set(significant):
            for entry_id in self._postings.get(word, ()):
                hits[entry_id] += 1
        needed = len(set(significant)) - (1 if len(set(significant)) >= 3 else 0)
        return [self._entries[entry_id] for entry_id, count in hits.items() if count >= needed]

    def _score(self, entry: _Entry, folded_title: str, artists: list[set[str]],
               list_version: Version) -> Optional[Candidate]:
        compatible, version_exact = _versions_compatible(entry, list_version, folded_title, artists)
        version_exact = version_exact and compatible
        # Se compara cada parte del nombre tal cual y sin las palabras del
        # artista ni de la versión: "Distortion_Fear_2019_Remaster_Reactor_&_Raoul_Remix"
        # no tiene separador, y su título solo aparece al quitar lo demás
        noise = set().union(*artists) | set(list_version.key) | _VERSION_NOISE
        similarity, matched_title = 0.0, ""
        for text in entry.title_texts:
            for variant in (text, _without(text, noise)):
                ratio = SequenceMatcher(None, folded_title, variant).ratio()
                if ratio > similarity:
                    similarity, matched_title = ratio, variant
        if similarity < MIN_TITLE_SIMILARITY:
            return None
        artist_found = any(name <= entry.context_words for name in artists)
        score = (TITLE_WEIGHT * similarity + ARTIST_WEIGHT * artist_found + VERSION_WEIGHT * version_exact)
        return Candidate(host_path=entry.file.host_path, score=round(score, 2),
                         title_similarity=round(similarity, 3), artist_found=artist_found,
                         version_exact=version_exact, accepted=False, matched_title=matched_title,
                         other_artist=(bool(artists) and not artist_found and entry.names_artist
                                       and not _shares_artist_word(artists, entry, folded_title)),
                         other_version=not compatible)


def _without(text: str, noise: set[str]) -> str:
    return " ".join(word for word in text.split() if word not in noise and not _YEAR.match(word))


def _entry_for(file: IndexedFile) -> _Entry:
    path = PurePosixPath(file.host_path)
    name = parse_file_name(path.stem)
    title_texts = list(name.segments) or [fold(path.stem)]
    versions = list(name.versions)

    if file.tag_title:
        tag_core, tag_version = split_title_version(file.tag_title)
        if fold(tag_core):
            title_texts.append(fold(tag_core))
        if tag_version and is_version_text(tag_version):
            versions.append(classify_version(tag_version))

    folders = [fold(part) for part in path.parent.parts[-FOLDER_LEVELS:]]
    context = set(name.words)
    for text in folders + [fold(file.tag_artist), fold(file.tag_title)]:
        context.update(text.split())
    # "Artista - Título" tiene dos partes; "D2. Weekend" solo el título
    names_artist = len(name.segments) >= 2 or bool(file.tag_artist.strip())
    return _Entry(file=file, name=name, title_texts=tuple(title_texts), context_words=frozenset(context),
                  versions=tuple(versions), names_artist=names_artist)


def _artist_words(folded_name: str) -> set[str]:
    """Palabras de un artista que deben aparecer en el archivo.

    "DJ" se ignora: "Jorge León DJ" aparece como "Jorge Leon" y "DJ Ogalla"
    como "Ogalla". Las iniciales sueltas se juntan: "J.K." es "jk".
    """
    words_list = folded_name.split()
    if words_list and all(len(word) == 1 for word in words_list):
        return {"".join(words_list)}
    all_words = set(words_list)
    return all_words - {"dj"} or all_words


# Palabras de un artista que no sirven para reconocerlo
_GENERIC_ARTIST_WORDS = {"dj", "mc", "the", "and", "vs", "feat", "pres", "presents", "por", "con", "with",
                         "de", "del", "la", "el", "los", "las", "vol", "club", "dance", "project", "band"}


def _shares_artist_word(artists: list[set[str]], entry: _Entry, folded_title: str) -> bool:
    """El archivo tiene alguna palabra propia del artista fuera del título.

    Sirve para no descartar como "otro artista" un nombre escrito de otra
    forma: "Versus - Vivela" para "Versus IV", o "Piropo" para "Piropo Dance Club".
    """
    outside_title = entry.context_words - set(folded_title.split())
    for name in artists:
        significant = {word for word in name if len(word) >= 3 and word not in _GENERIC_ARTIST_WORDS}
        if significant & outside_title:
            return True
    return False


def _list_version(text: str) -> Version:
    """La versión de la lista cuenta solo si de verdad es una versión.

    "(Masters of Hardcore Anthem 2007)" es una anotación y no obliga a que el
    archivo la tenga.
    """
    if not text or not is_version_text(text):
        return NO_VERSION
    return classify_version(text)


def _versions_compatible(entry: _Entry, list_version: Version, folded_title: str,
                         artists: list[set[str]]) -> tuple[bool, bool]:
    """(¿puede ser la misma canción?, ¿coincide exactamente la versión?)."""
    title_words = set(folded_title.split())
    # "remix", "vip"… sueltos en el nombre que no son parte del título
    loose_markers = entry.name.loose_markers - title_words

    if list_version.neutral:
        # Si la lista pide la versión original ("Original Mix"), un remix no vale
        # aunque sea de los propios artistas
        named = [version for version in entry.versions
                 if not version.neutral and (list_version.text or not _is_own_version(version, artists))]
        return (not named and not loose_markers), True

    named = [version for version in entry.versions if not version.neutral]

    wanted = list_version.key
    for version in named:
        if wanted and len(wanted & version.key) / len(wanted) >= MIN_VERSION_OVERLAP:
            return True, True
    if not wanted:
        return False, False
    # Las palabras de la versión pueden estar en el texto de la del archivo
    # aunque su clave sea otra: "Remix" en "(Rmx 07)"
    if any(wanted <= set(words(version.text)) for version in named):
        return True, False
    # O en el nombre sin paréntesis: "Distortion_Fear_2019_Remaster_Reactor_&_Raoul_Remix".
    # Solo si el archivo no declara versión: en "Raul Soto & Miguel Serna -
    # Living On A Prayer (Original Mix)" esas palabras son el artista
    if not entry.versions and wanted <= entry.name.words:
        return True, False
    return False, False


def _is_own_version(version: Version, artists: list[set[str]]) -> bool:
    """La versión lleva el nombre de los propios artistas de la lista.

    "Rising (Raul Soto & Miguel Serna Remix)" es la "Rising" de Raúl Soto &
    Miguel Serna: en las listas, el artista de un remix suele ser quien lo hace.
    """
    artist_words = set().union(*artists)
    return bool(version.key) and version.key <= artist_words


def _accepted_paths(candidates: list[Candidate], has_artist: bool) -> set[str]:
    """Qué candidatos son copias de la canción.

    Si hay candidatos seguros (título muy parecido y, si la lista lo dice,
    con el artista), son esos. Si no, los que están cerca del mejor, salvo
    los que son de otro artista: "DJ Albert - Complicated" no es la
    "Complicated" de Jorge León aunque el título coincida. Esos quedan como
    candidatos para elegirlos a mano.
    """
    sure = {candidate.host_path for candidate in candidates if _is_sure(candidate, has_artist)}
    if sure:
        return sure
    possible = [candidate for candidate in candidates
                if not candidate.other_artist and not candidate.other_version]
    if not possible:
        return set()
    best = possible[0].score
    return {candidate.host_path for candidate in possible if candidate.score >= best - CLOSE_SCORE_MARGIN}


def _is_sure(candidate: Candidate, has_artist: bool) -> bool:
    return (candidate.title_similarity >= SURE_TITLE_SIMILARITY and candidate.version_exact
            and (candidate.artist_found or not has_artist))


def _confidence(candidates: list[Candidate], has_artist: bool, trimmed: bool) -> str:
    accepted = [candidate for candidate in candidates if candidate.accepted]
    # Sin copias aceptadas pero con candidatos (de otros artistas): que los mire el usuario
    if not accepted or not has_artist:
        return CONFIDENCE_REVIEW
    # Si el recorte ha dejado fuera candidatos que podían ser copias, no es seguro.
    # Si lo último que queda ya está descartado, lo recortado puntuaba aún menos.
    if trimmed and candidates[-1].accepted:
        return CONFIDENCE_REVIEW
    if not all(_is_sure(candidate, has_artist) for candidate in accepted):
        return CONFIDENCE_REVIEW
    # Copias aceptadas con títulos distintos ("Another World" y "Another Worlds")
    if len({candidate.matched_title for candidate in accepted}) > 1:
        return CONFIDENCE_REVIEW
    # Otra canción muy parecida que no se ha aceptado: mejor que lo mire el usuario
    worst_accepted = min(candidate.score for candidate in accepted)
    rivals = [candidate for candidate in candidates
              if not candidate.accepted and not candidate.other_version
              and candidate.score >= worst_accepted - CLOSE_SCORE_MARGIN]
    return CONFIDENCE_REVIEW if rivals else CONFIDENCE_SURE


def _with_accepted(candidate: Candidate, accepted: bool) -> Candidate:
    return Candidate(host_path=candidate.host_path, score=candidate.score,
                     title_similarity=candidate.title_similarity, artist_found=candidate.artist_found,
                     version_exact=candidate.version_exact, accepted=accepted,
                     matched_title=candidate.matched_title, other_artist=candidate.other_artist,
                     other_version=candidate.other_version)
