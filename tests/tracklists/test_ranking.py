"""Elección de la mejor copia y estado de calidad."""

import pytest

from src.tracklists.ranking import (MANUAL_NONE, STATE_LOW_QUALITY, STATE_NOT_FOUND, STATE_OPTIMAL,
                                    STATE_PENDING, Copy, best_copy, evaluate, evaluate_playlist_track)


def copy(path, classification="legitimate", bitrate=None, cutoff=None, duration=None):
    return Copy(host_path=path, analysis={
        "format": "." + path.rsplit(".", 1)[-1], "classification": classification,
        "bitrate": bitrate, "cutoff_frequency": cutoff, "duration": duration})


def test_real_quality_beats_the_format():
    fake_flac = copy("/m/a.flac", "fake", bitrate=900_000)
    good_mp3 = copy("/m/a.mp3", bitrate=320_000)

    assert best_copy([fake_flac, good_mp3]) == good_mp3


def test_lossless_beats_mp3():
    wav = copy("/m/a.wav", bitrate=1_411_000)
    mp3 = copy("/m/a.mp3", bitrate=320_000)

    assert best_copy([mp3, wav]) == wav


def test_mp3_bitrate_then_cutoff():
    mp3_256 = copy("/m/a 256.mp3", bitrate=256_000, cutoff=20_000)
    mp3_320_low_cut = copy("/m/a 320 b.mp3", bitrate=320_000, cutoff=16_000)
    mp3_320_high_cut = copy("/m/a 320 a.mp3", bitrate=320_000, cutoff=20_000)

    assert best_copy([mp3_256, mp3_320_low_cut, mp3_320_high_cut]) == mp3_320_high_cut


def test_duration_breaks_the_tie():
    short = copy("/m/a.flac", cutoff=21_000, duration=190)
    long = copy("/m/b.flac", cutoff=21_000, duration=342)

    assert best_copy([short, long]) == long


def test_full_tie_is_resolved_by_path():
    first = copy("/m/a.flac", cutoff=21_000, duration=300)
    second = copy("/m/b.flac", cutoff=21_000, duration=300)

    assert best_copy([second, first]) == first


def test_optimal_lossless_and_mp3_320():
    assert evaluate([copy("/m/a.flac")], []).state == STATE_OPTIMAL
    evaluation = evaluate([copy("/m/a.mp3", bitrate=320_000)], [])
    assert (evaluation.state, evaluation.reason) == (STATE_OPTIMAL, "MP3 legítimo")


def test_only_fake_copies():
    copies = [copy("/m/a.flac", "fake", cutoff=16_000), copy("/m/b.flac", "fake", cutoff=19_000)]

    evaluation = evaluate(copies, copies)

    assert (evaluation.state, evaluation.reason) == (STATE_LOW_QUALITY, "Solo copias fake")
    assert evaluation.chosen.host_path == "/m/b.flac"


def test_legitimate_mp3_below_320_is_low_quality():
    evaluation = evaluate([copy("/m/a.mp3", bitrate=256_000)], [])

    assert (evaluation.state, evaluation.reason) == (STATE_LOW_QUALITY, "MP3 de 256 kbps")


def test_suspicious_and_error():
    assert evaluate([copy("/m/a.flac", "suspicious")], []).reason == "La mejor copia es sospechosa"
    assert evaluate([copy("/m/a.flac", "error")], []).reason == "No se ha podido analizar"


def test_not_found_and_pending():
    assert evaluate([], []).state == STATE_NOT_FOUND
    assert evaluate([Copy("/m/a.flac")], []).state == STATE_PENDING


def test_manual_choice_wins_over_the_automatic_one():
    wav = copy("/m/a.wav")
    mp3 = copy("/m/a.mp3", bitrate=192_000)

    evaluation = evaluate([wav], [wav, mp3], manual_choice="/m/a.mp3")

    assert evaluation.chosen == mp3
    assert (evaluation.state, evaluation.reason) == (STATE_LOW_QUALITY, "MP3 de 192 kbps")


def test_manual_none_and_stale_manual_choice():
    wav = copy("/m/a.wav")

    assert evaluate([wav], [wav], manual_choice=MANUAL_NONE).state == STATE_NOT_FOUND
    # La copia elegida ya no es candidata (se ha borrado): vuelve la elección automática
    assert evaluate([wav], [wav], manual_choice="/m/borrada.mp3").chosen == wav


def test_not_found_with_candidates_says_there_is_something_to_review():
    other = copy("/m/otro artista.flac")

    evaluation = evaluate([], [other])

    assert (evaluation.state, evaluation.reason) == (STATE_NOT_FOUND, "No encontrada (hay títulos parecidos para revisar)")


# --- Canciones de una playlist, que ya usan un archivo -----------------------------

def playlist_copy(path, classification, bitrate=None, cutoff=20000, duration=300):
    return Copy(path, {"classification": classification, "format": path[path.rfind("."):], "bitrate": bitrate,
                       "cutoff_frequency": cutoff, "duration": duration})


@pytest.mark.parametrize("source, other, replaced", [
    # Óptimo: no se cambia por otro equivalente aunque tenga más corte
    (playlist_copy("/a.wav", "legitimate", cutoff=20000), playlist_copy("/b.flac", "legitimate", cutoff=22000), False),
    (playlist_copy("/a.flac", "fake"), playlist_copy("/b.wav", "legitimate"), True),
    (playlist_copy("/a.flac", "fake"), playlist_copy("/b.wav", "suspicious"), True),
    (playlist_copy("/a.flac", "fake"), playlist_copy("/b.wav", "fake"), False),
    (playlist_copy("/a.mp3", "legitimate", 192000), playlist_copy("/b.mp3", "legitimate", 256000), True),
    (playlist_copy("/a.wav", "suspicious"), playlist_copy("/b.mp3", "legitimate", 192000), False),
    (playlist_copy("/a.m4a", "error"), playlist_copy("/b.wav", "suspicious"), False),
    (playlist_copy("/a.m4a", "error"), playlist_copy("/b.mp3", "legitimate", 320000), True),
])
def test_playlist_file_changes_only_for_a_real_improvement(source, other, replaced):
    result = evaluate_playlist_track(source, [other], [source, other])

    assert result.chosen == (other if replaced else source)


def test_doubtful_match_does_not_change_the_playlist_file():
    source, other = playlist_copy("/a.flac", "fake"), playlist_copy("/b.wav", "legitimate")

    assert evaluate_playlist_track(source, [other], [source, other], sure=False).chosen == source
    assert evaluate_playlist_track(source, [other], [source, other], "/b.wav", sure=False).chosen == other


@pytest.mark.parametrize("duration, replaced", [(309, True), (291, True), (311, False), (210, False), (None, False)])
def test_playlist_file_only_changes_for_the_same_length(duration, replaced):
    source = playlist_copy("/a.flac", "fake")
    other = playlist_copy("/b.wav", "legitimate", duration=duration)

    assert evaluate_playlist_track(source, [other], [source, other]).chosen == (other if replaced else source)
    assert evaluate_playlist_track(source, [other], [source, other], "/b.wav").chosen == other
