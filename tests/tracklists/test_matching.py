"""Coincidencia entre canciones de una lista y archivos de la biblioteca.

Los nombres de archivo son reales, tomados de la biblioteca del usuario.
"""

from src.tracklists.matching import (CONFIDENCE_REVIEW, CONFIDENCE_SURE, MAX_CANDIDATES, FileMatcher,
                                     IndexedFile)

MUSICA = "/Volumes/TRAKTOR_NVME/Musica"


def matcher(*paths, tags=None):
    tags = tags or {}
    return FileMatcher(IndexedFile(host_path=path, tag_artist=tags.get(path, ("", ""))[0],
                                   tag_title=tags.get(path, ("", ""))[1]) for path in paths)


def accepted_paths(match):
    return [candidate.host_path for candidate in match.accepted]


def test_underscores_and_track_number():
    path = f"{MUSICA}/Stunned Guys/101_the_stunned_guys_-_raise_cain_(masters_of_hardcore_anthem_2007).flac"

    match = matcher(path).match("The Stunned Guys", "Raise Cain")

    assert accepted_paths(match) == [path]
    assert match.confidence == CONFIDENCE_SURE


def test_artist_in_the_folder():
    path = f"{MUSICA}/Distortion/DJ Distortion - Raveworld.mp3"

    match = matcher(path).match("Distortion", "Raveworld")

    assert accepted_paths(match) == [path]
    assert match.candidates[0].artist_found


def test_artist_only_in_the_folder_above():
    path = f"{MUSICA}/Javi Boss/Violet Hardcore/01 - Violet Hardcore.wav"

    match = matcher(path).match("Javi Boss", "Violet Hardcore")

    assert match.confidence == CONFIDENCE_SURE


def test_reversed_order():
    path = f"{MUSICA}/Chumi DJ/05. I Wanna Feel That Song (Perfect Mix) - EDU.flac"

    match = matcher(path).match("EDU", "I Wanna Feel That Song", "Perfect Mix")

    assert accepted_paths(match) == [path]
    assert match.confidence == CONFIDENCE_SURE


def test_different_song_of_the_same_artist_is_not_a_candidate():
    mask = f"{MUSICA}/RoughSketch/RoughSketch - Mask.mp3"
    muscari = f"{MUSICA}/RoughSketch/RoughSketch - Muscari.mp3"

    match = matcher(mask, muscari).match("RoughSketch", "Mask")

    assert [candidate.host_path for candidate in match.candidates] == [mask]


def test_requested_remix_only_matches_that_remix():
    juanma = "/Users/pedro/MUSICA/Dasha - My Way (DJ Juanma Remix).wav"
    wokan = "/Users/pedro/MUSICA/B. Dasha - My Way (Tim Wokan Remix).wav"

    match = matcher(juanma, wokan).match("Dasha", "My Way", "DJ Juanma Remix")

    assert [candidate.host_path for candidate in match.candidates] == [juanma]


def test_original_does_not_match_named_remixes_but_does_match_neutral_versions():
    remastered = f"{MUSICA}/Distortion/Distortion - Raveworld (Remastered).mp3"
    remix = f"{MUSICA}/Distortion/Distortion - Raveworld (X Remix).mp3"
    original = f"{MUSICA}/Distortion/DJ Distortion - Raveworld.mp3"

    match = matcher(remastered, remix, original).match("Distortion", "Raveworld")

    assert sorted(accepted_paths(match)) == sorted([remastered, original])
    assert remix not in [candidate.host_path for candidate in match.candidates]


def test_loose_remix_in_the_name_is_not_the_original():
    loose = f"{MUSICA}/Distortion/Distortion_Fear_2019_Remaster_Reactor_&_Raoul_Remix.mp3"

    assert matcher(loose).match("Distortion", "Fear").candidates == []


def test_requested_remix_found_without_parentheses():
    loose = f"{MUSICA}/Distortion/Distortion_Fear_2019_Remaster_Reactor_&_Raoul_Remix.mp3"

    match = matcher(loose).match("Distortion", "Fear", "Reactor & Raoul Remix")

    assert [candidate.host_path for candidate in match.candidates] == [loose]


def test_mix_and_remix_are_equivalent():
    path = f"{MUSICA}/Tha Playah/Tha Playah & DJ Mad Dog - Enter the Time Machine (DJ Mad Dog Remix).flac"

    match = matcher(path).match("Tha Playah & DJ Mad Dog", "Enter the Time Machine", "DJ Mad Dog Mix")

    assert match.confidence == CONFIDENCE_SURE


def test_list_annotation_in_parentheses_is_not_a_version():
    path = f"{MUSICA}/Stunned Guys/The Stunned Guys - Raise Cain.flac"

    match = matcher(path).match("The Stunned Guys", "Raise Cain (Masters of Hardcore Anthem 2007)")

    assert accepted_paths(match) == [path]


def test_tags_are_used_when_the_name_has_no_artist():
    path = f"{MUSICA}/Varios/03.flac"

    match = matcher(path, tags={path: ("Angerfist", "Dominator")}).match("Angerfist", "Dominator")

    assert match.confidence == CONFIDENCE_SURE


def test_file_without_artist_is_doubtful():
    path = "/Users/pedro/MUSICA/D2. Weekend.wav"

    match = matcher(path).match("Versus", "Weekend")

    assert accepted_paths(match) == [path]
    assert match.confidence == CONFIDENCE_REVIEW


def test_list_row_without_artist_is_doubtful():
    path = f"{MUSICA}/Versus/Versus - Style One.wav"

    match = matcher(path).match("", "Style One")

    assert accepted_paths(match) == [path]
    assert match.confidence == CONFIDENCE_REVIEW


def test_several_copies_of_the_same_song_are_all_accepted():
    copies = [f"{MUSICA}/RoughSketch/RoughSketch - No more loop (Endymion Remix).mp3",
              f"{MUSICA}/RoughSketch/RoughSketch - No more loop (Endymion remix) (2).mp3",
              f"/Users/pedro/MUSICA/RoughSketch - No More Loop (Endymion Remix).flac"]

    match = matcher(*copies).match("RoughSketch", "No More Loop", "Endymion Remix")

    assert sorted(accepted_paths(match)) == sorted(copies)
    assert match.confidence == CONFIDENCE_SURE


def test_similar_but_different_title_makes_it_doubtful():
    exact = f"{MUSICA}/Polaris/Polaris - Another World.wav"
    other = f"{MUSICA}/Polaris/Polaris - Another World 2.wav"

    match = matcher(exact, other).match("Polaris", "Another World")

    assert match.candidates[0].host_path == exact
    assert match.confidence == CONFIDENCE_REVIEW


def test_trimmed_candidates_of_other_artists_keep_the_match_sure():
    paths = [f"{MUSICA}/Intros/Artista {n} - Intro.wav" for n in range(MAX_CANDIDATES + 5)]

    match = matcher(*paths).match("Artista 1", "Intro")

    assert len(match.candidates) == MAX_CANDIDATES
    assert match.trimmed
    assert accepted_paths(match) == [f"{MUSICA}/Intros/Artista 1 - Intro.wav"]
    assert match.confidence == CONFIDENCE_SURE


def test_trimming_copies_of_the_song_makes_it_doubtful():
    paths = [f"{MUSICA}/Disco {n}/Angerfist - Intro.wav" for n in range(MAX_CANDIDATES + 5)]

    match = matcher(*paths).match("Angerfist", "Intro")

    assert match.trimmed
    assert match.confidence == CONFIDENCE_REVIEW


def test_same_title_by_another_artist_is_not_a_copy():
    other = "/Users/pedro/MUSICA/Makina/DJ Albert - Complicated.flac"
    untitled = "/Users/pedro/MUSICA/Bit Music/A1.Complicated.wav"

    match = matcher(other, untitled).match("Jorge León DJ", "Complicated")

    # El de otro artista queda como candidato, para elegirlo a mano, pero no se acepta
    assert sorted(c.host_path for c in match.candidates) == sorted([other, untitled])
    assert accepted_paths(match) == [untitled]
    assert match.confidence == CONFIDENCE_REVIEW


def test_only_other_artists_means_no_copy_but_review():
    other = "/Users/pedro/MUSICA/Makina/DJ Albert - Complicated.flac"

    match = matcher(other).match("Jorge León DJ", "Complicated")

    assert [c.host_path for c in match.candidates] == [other]
    assert accepted_paths(match) == []
    assert match.confidence == CONFIDENCE_REVIEW


def test_another_artist_in_the_tags_is_not_a_copy():
    path = f"{MUSICA}/Varios/03.flac"

    match = matcher(path, tags={path: ("Scott Brown", "All I Want")}).match("Night Shift feat. Irene", "All I Want")

    assert accepted_paths(match) == []


def test_dj_is_ignored_in_artist_names():
    path = f"{MUSICA}/Ogalla/Ogalla - Rock & Roll.flac"

    match = matcher(path).match("DJ Ogalla", "Rock & Roll")

    assert match.confidence == CONFIDENCE_SURE


def test_no_candidates():
    match = matcher(f"{MUSICA}/RoughSketch/RoughSketch - Mask.mp3").match("Polaris", "Another World")

    assert match.candidates == [] and match.confidence is None


def test_artist_written_differently_is_still_a_possible_copy():
    versus = "/Users/pedro/MUSICA/A. Versus - Vivela.wav"
    piropo = f"{MUSICA}/Piropo/01 - Piropo - Side By Side.flac"
    jk = "/Users/pedro/MUSICA/JK - You & I (Raul Soto & Miguel Serna Remix).mp3"
    files = matcher(versus, piropo, jk)

    assert accepted_paths(files.match("Versus IV", "Vívela")) == [versus]
    assert accepted_paths(files.match("Piropo Dance Club", "Side by Side")) == [piropo]
    jk_match = files.match("J.K.", "You & I", "Miguel Serna & Raúl Soto Remix")
    assert accepted_paths(jk_match) == [jk]
    assert jk_match.confidence == CONFIDENCE_SURE


def test_remix_named_after_the_list_artists_is_their_song():
    # La etiqueta dice "Rising (Raul Soto & Miguel Serna Remix)": es la versión de los artistas de la lista
    folder = f"{MUSICA}/Cantaos/Miguel Serna/Raul Soto & Miguel Serna, David Max - Rising"
    own = f"{folder}/Raul Soto & Miguel Serna - Rising.mp3"
    other = f"{folder}/David Max - Rising.mp3"
    tags = {own: ("Raul Soto & Miguel Serna", "Rising (Raul Soto & Miguel Serna Remix)"),
            other: ("David MAX", "Rising (David MAX Remix)")}

    match = matcher(own, other, tags=tags).match("Raúl Soto & Miguel Serna", "Rising")

    assert accepted_paths(match) == [own]
    assert match.confidence == CONFIDENCE_SURE


def test_remix_by_another_artist_is_still_a_different_song():
    path = f"{MUSICA}/Angerfist/Angerfist - Dominator (Miss K8 Remix).flac"

    match = matcher(path).match("Angerfist", "Dominator")

    assert accepted_paths(match) == []


def test_own_remix_is_not_the_original_mix_the_list_asks_for():
    path = f"{MUSICA}/Cantaos/Vicente Ferrer Ft. Starhoney - Close To Me (Miguel Serna & Raúl Soto Remix).flac"

    match = matcher(path).match("DJ Raúl Soto & DJ Miguel Serna", "Close to Me", "Original Mix")

    assert accepted_paths(match) == []


def test_dropped_g_and_explicit_original_mix():
    folder = (f"{MUSICA}/Cantaos/Miguel Serna/PS-0043-MX MASTER Dj Raul Soto & Dj Miguel Serna Ft. Jordan James"
              " - Living On A Prayer")
    remix = (f"{folder}/Dj Raul Soto & Dj Miguel Serna Feat Jordan James - Living On A Prayer"
             " (Raul Soto & Miguel Serna Mix) (PASSWORD043).MP3")
    original = (f"{folder}/Dj Raul Soto & Dj Miguel Serna Feat Jordan James - Living On A Prayer"
                " (Original Mix) (PASSWORD043).MP3")
    tags = {remix: ("DJ Raul Soto And DJ Miguel Serna Ft. Jordan James",
                    "Living On A Prayer (Raul Soto And Miguel Serna Remix)"),
            original: ("DJ Raul Soto And DJ Miguel Serna Ft. Jordan James", "Living On A Prayer (Original Mix)")}

    match = matcher(remix, original, tags=tags).match("Jordan James", "Livin’ on a Prayer",
                                                       "Miguel Serna & Raúl Soto Remix")

    assert accepted_paths(match) == [remix]
    assert match.confidence == CONFIDENCE_SURE


def test_only_remixes_are_offered_for_review_but_not_accepted():
    folder = f"{MUSICA}/Cantaos/Dj Litos/PS-0036-MX MASTER Dj Litos Presents. Barracas - I Kissed A Girl"
    di_carlo = f"{folder}/Dj Litos Presents. Barracas - I Kissed A Girl ( Di Carlo Remix).mp3"
    serna = f"{folder}/Dj Litos Presents. Barracas - I Kissed A Girl (Raul Soto & Miguel Serna Remix).mp3"
    tags = {di_carlo: ("DJ Litos, Barracas", "I Kissed A Girl (Di Carlo Rmx)"),
            serna: ("DJ Litos, Barracas", "I Kissed A Girl (Raul Soto & Miguel Serna Rmx)")}

    match = matcher(di_carlo, serna, tags=tags).match("DJ Litos & Barracas", "I Kissed a Girl")

    assert sorted(candidate.host_path for candidate in match.candidates) == [di_carlo, serna]
    assert accepted_paths(match) == []
    assert match.confidence == CONFIDENCE_REVIEW


def test_other_versions_are_not_offered_when_the_song_is_found():
    original = f"{MUSICA}/Angerfist/Angerfist - Dominator.flac"
    remix = f"{MUSICA}/Angerfist/Angerfist - Dominator (Miss K8 Remix).flac"

    match = matcher(original, remix).match("Angerfist", "Dominator")

    assert [candidate.host_path for candidate in match.candidates] == [original]
    assert match.confidence == CONFIDENCE_SURE
