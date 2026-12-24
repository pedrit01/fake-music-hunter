"""Normalización de nombres de archivo y de canciones."""

import pytest

from src.tracklists.normalize import (classify_version, fold, parse_file_name, split_artists,
                                      split_title_version, strip_track_prefix)


def test_fold_removes_accents_apostrophes_and_punctuation():
    assert fold("When You’re Gone · Vívela!") == "when youre gone vivela"
    assert fold("Tha Playah & DJ Mad Dog") == "tha playah and dj mad dog"
    assert fold("Joe DJ Rmx") == "joe dj remix"


@pytest.mark.parametrize("stem, expected", [
    ("101_the_stunned_guys", "the_stunned_guys"),
    ("05. I Wanna Feel That Song", "I Wanna Feel That Song"),
    ("10 - Bassdrum Project - Let the Beat Bang", "Bassdrum Project - Let the Beat Bang"),
    ("B2. Javi Boss - Here We Come", "Javi Boss - Here We Come"),
    ("B. Dasha - My Way", "Dasha - My Way"),
    ("cd2 - Angerfist - Dominator", "Angerfist - Dominator"),
    ("2pac - Changes", "2pac - Changes"),
    ("1999", "1999"),
])
def test_track_and_side_prefixes(stem, expected):
    assert strip_track_prefix(stem) == expected


@pytest.mark.parametrize("stem, segments, versions", [
    ("101_the_stunned_guys_-_raise_cain_(masters_of_hardcore_anthem_2007)",
     ("the stunned guys", "raise cain"), []),
    ("B2. Javi Boss - Here We Come (Remix Outblast! MOH)",
     ("javi boss", "here we come"), [(False, {"outblast", "moh"})]),
    ("RoughSketch - No more loop (Endymion Remix) (2)",
     ("roughsketch", "no more loop"), [(False, {"endymion"})]),
    ("damage inc- Turn around - The Viper remix",
     ("damage inc", "turn around"), [(False, {"viper"})]),
    ("Distortion - Raveworld (Remastered)",
     ("distortion", "raveworld"), [(True, set())]),
    ("01_dj_mantes_vs_rockwool_-_a1_-_evil-bc",
     ("dj mantes vs rockwool", "evil bc"), []),
])
def test_parse_file_name(stem, segments, versions):
    parsed = parse_file_name(stem)

    assert parsed.segments == segments
    assert [(version.neutral, set(version.key)) for version in parsed.versions] == versions


def test_loose_remix_without_parentheses_is_detected():
    parsed = parse_file_name("Distortion_Fear_2019_Remaster_Reactor_&_Raoul_Remix")

    assert "remix" in parsed.loose_markers
    assert {"reactor", "raoul"} <= parsed.words


def test_words_keep_a_leading_number_that_is_part_of_the_artist():
    assert {"4", "strings"} <= parse_file_name("4 Strings - Take Me Away").words


@pytest.mark.parametrize("text, neutral, key", [
    ("Original Mix", True, set()),
    ("2019 Remaster", True, set()),
    ("Extended Mix", True, set()),
    ("Radio Edit", True, set()),
    ("Angerfist Remix", False, {"angerfist"}),
    ("DJ Mad Dog Mix", False, {"dj", "mad", "dog"}),
    ("Outblast & Angerfist Remix", False, {"outblast", "angerfist"}),
    ("VIP", False, {"vip"}),
])
def test_classify_version(text, neutral, key):
    version = classify_version(text)

    assert version.neutral is neutral
    assert set(version.key) == key


def test_dj_mad_dog_mix_and_remix_are_the_same_version():
    assert classify_version("DJ Mad Dog Mix").key == classify_version("DJ Mad Dog Remix").key


@pytest.mark.parametrize("title, expected", [
    ("Heroes (DJ Juanma Remix)", ("Heroes", "DJ Juanma Remix")),
    ("Dominator (Outblast & Angerfist Remix) (Act of Rage Edit)",
     ("Dominator", "Outblast & Angerfist Remix Act of Rage Edit")),
    ("Rising", ("Rising", "")),
    ("(Untitled)", ("(Untitled)", "")),
])
def test_split_title_version(title, expected):
    assert split_title_version(title) == expected


def test_split_artists():
    assert split_artists("Night Shift feat. Irene")[:2] == ["night shift", "irene"]
    assert split_artists("Raúl Soto & Miguel Serna presents Rodri DJota")[:3] == [
        "raul soto", "miguel serna", "rodri djota"]
    assert split_artists("") == []


def test_dropped_g_apostrophe_is_restored():
    assert fold("Livin’ on a Prayer") == "living on a prayer"
    assert fold("Rockin' All Over") == "rocking all over"
    assert fold("Brain's Rock 'n' Roll") == "brains rock n roll"
