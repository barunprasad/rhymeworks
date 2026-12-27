"""Music tracks (kidzone/music.py): files, the 60 s sample lyrics, joining a redone part, and the worker commands."""
import shutil
import subprocess
import tomllib

import pytest

from kidzone import music, paths
from kidzone.studio import worker

LYRICS = """[Intro]
Uttishthata, jaagrata

[Verse 1]
At four in the morning, the streetlights still on,

[Pre-Chorus]
I was not born to wait, I was not made to rest.

[Chorus]
Uttishthata! Jaagrata!

[Verse 2]
They said it was far and the road was too steep,
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "HOME", tmp_path)
    return tmp_path


def test_sample_lyrics_stop_after_the_first_chorus():
    s = music.sample_lyrics(LYRICS)
    assert "[Chorus]" in s and "Uttishthata! Jaagrata!" in s
    assert "Verse 2" not in s and "too steep" not in s


def test_sample_lyrics_at_most_four_sections():
    text = "\n".join(f"[Verse {i}]\nline {i}" for i in range(1, 8))
    s = music.sample_lyrics(text)
    assert "line 4" in s and "line 5" not in s


def test_create_update_and_settings_round_trip(home):
    slug = music.create("Arise (उत्तिष्ठत)", "en", 'band, "quoted" voice', 128, 215, LYRICS)
    assert slug == "arise" and (home / "music" / "arise" / "takes").is_dir()
    assert music.create("Arise", "en").startswith("arise-")   # never overwrites another song
    music.update(slug, {"take": "take_1.wav", "artist": None}, {"prompt": "a mountain at dawn"})
    data = music.load(slug)
    assert data["track"]["title"] == "Arise (उत्तिष्ठत)" and data["track"]["style"] == 'band, "quoted" voice'
    assert data["track"]["take"] == "take_1.wav" and "artist" not in data["track"]
    assert data["cover"]["prompt"] == "a mountain at dawn"
    assert music.lyrics(slug).startswith("[Intro]")
    music.save_settings(artist="  Someone  ", album="")
    assert music.settings() == {"artist": "Someone", "album": ""}
    tomllib.loads((home / "music" / "music.toml").read_text())


def test_bad_names_and_languages(home):
    with pytest.raises(ValueError):
        music.track_dir("../episodes")
    with pytest.raises(ValueError):
        music.create("Song", "fr")
    with pytest.raises(ValueError):
        music.create("  ")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_splice_keeps_length_and_the_untouched_parts(tmp_path):
    def tone(path, freq):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration=20:sample_rate=48000",
                        "-c:a", "pcm_s16le", str(path)], check=True)
    orig, new = tmp_path / "a.wav", tmp_path / "b.wav"
    tone(orig, 440)
    tone(new, 660)
    middle, tail = tmp_path / "mid.wav", tmp_path / "tail.wav"
    music.splice(orig, new, 6.0, 12.0, middle)
    music.splice(orig, new, 6.0, None, tail)
    for f in (middle, tail):
        assert abs(music._duration(f) - 20.0) < 0.05

    def raw(path, start, dur):
        return subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(dur), "-i", str(path), "-f", "s16le", "-"],
                              capture_output=True, check=True).stdout
    assert raw(middle, 1, 3) == raw(orig, 1, 3)          # before the part: the original, sample for sample
    assert raw(middle, 15, 3) == raw(orig, 15, 3)        # after the part: the original again
    assert raw(middle, 8, 2) == raw(new, 8, 2)           # inside: the redone audio
    assert raw(tail, 15, 3) == raw(new, 15, 3)           # to the end: redone up to the last sample


def test_worker_commands_for_music():
    takes = worker.command_for("music", "arise", {"action": "takes", "n": 2, "seconds": 60})
    assert takes[-7:] == ["music", "arise", "takes", "--n", "2", "--seconds", "60"]
    fix = worker.command_for("music", "arise", {"action": "fix", "n": 3, "take": "take_4.wav", "start": 288.0, "end": None, "words": "[Outro]\nx"})
    assert fix[fix.index("fix"):] == ["fix", "--n", "3", "--take", "take_4.wav", "--start", "288.0", "--words", "[Outro]\nx"]
    assert worker.command_for("music_export", "arise", {})[-3:] == ["music", "arise", "export"]
    assert "music_export" in worker.QUICK and "music" in worker.ACE_KINDS
    assert worker.pending_items("arise", "music", None, None, {"n": 3}) == 3
