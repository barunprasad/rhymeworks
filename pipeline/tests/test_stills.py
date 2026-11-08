"""Stills episodes ([episode] kind = "stills"): pictures at the episode's own size, shots without a scene, free shot
lengths, and assembly through stills_film.py instead of video clips."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from kidzone import pixar

FIX = Path(__file__).parent / "fixtures"

SPEC = """
[episode]
title = "Test stills"
output = "film.mp4"
kind = "stills"

[render]
width = 1920
height = 1080

[song]
audio = "song.wav"
line_seconds = 4.0
seconds = 30.0

[[shot]]
id = "p01"
seed = 1
key = "A lotus pond at dawn."
seconds = 9.5
move = "rise"
fx = ["rays", "dust"]
title = "titles/t1.png"

[[shot]]
id = "p02"
seed = 2
key = "{asha} waves on a hill."
gentle = true

[[shot]]
id = "p03"
seed = 3
scene = "meadow"
key = "{asha} runs across the meadow."
"""


@pytest.fixture
def ep(tmp_path, monkeypatch):
    monkeypatch.setattr(pixar, "REGISTRY", FIX / "registry.toml")
    monkeypatch.setattr(pixar, "ASSETS", tmp_path / "assets")
    p = tmp_path / "episode.toml"
    p.write_text(SPEC)
    return pixar.load(p)


def test_stills_keys_use_the_episode_size_and_need_no_scene(ep):
    a, b, c = ep.shots
    assert ep.stills
    assert (a.key.width, a.key.height) == (1920, 1080)
    assert a.key.images == [] and a.key.scene == ""                    # text only: plain FLUX.2
    assert [p.name for p in b.key.images] == ["asha.png"]               # the character is the first (and only) image
    assert "(first image)" in b.key.prompt and "first image as the scene" not in b.key.prompt
    assert [p.name for p in c.key.images] == ["meadow.png", "asha.png"]
    assert "(second image)" in c.key.prompt and c.key.prompt.startswith("Use the first image as the scene")


def test_stills_shot_lengths_and_looks(ep):
    a, b, c = ep.shots
    assert a.dur == 9.5 and b.dur == 4.0 and c.dur == pytest.approx(30.0 - 13.5)   # last shot runs to the song end
    assert a.look == {"move": "rise", "fx": ["rays", "dust"], "title": "titles/t1.png"} and b.look == {"gentle": True}


def test_render_key_picks_the_tool_and_size(ep, monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(pixar, "_run", lambda cmd, dry, **kw: calls.append(cmd))
    pixar.render_key(ep.shots[0].key, tmp_path / "a.png")
    pixar.render_key(ep.shots[1].key, tmp_path / "b.png")
    assert "mflux-generate-flux2" in calls[0] and "--image-paths" not in calls[0]
    assert "mflux-generate-flux2-edit" in calls[1]
    assert calls[0][calls[0].index("--width") + 1] == "1920" and calls[0][calls[0].index("--height") + 1] == "1080"


def test_clip_episode_keys_stay_720p(tmp_path, monkeypatch):
    monkeypatch.setattr(pixar, "REGISTRY", FIX / "registry.toml")
    p = tmp_path / "episode.toml"
    p.write_text(SPEC.replace('kind = "stills"\n', "").replace("[[shot]]\nid = \"p01\"", "[[shot]]\nid = \"p01\"\nscene = \"meadow\""))
    e = pixar.load(p)
    assert not e.stills and (e.shots[0].key.width, e.shots[0].key.height) == (1280, 720)


def test_assemble_writes_the_film_spec_and_skips_clips(ep, monkeypatch):
    calls = []
    monkeypatch.setattr(pixar, "_run", lambda cmd, dry, **kw: calls.append(cmd))
    monkeypatch.setattr(pixar, "_probe_seconds", lambda p: 30.0)
    pixar.assemble(ep)
    film = json.loads((ep.dir / "film.json").read_text())
    assert [Path(s["image"]).name for s in film["shots"]] == ["p01_a.png", "p02_a.png", "p03_a.png"]
    assert film["shots"][0]["title"] == str(ep.dir / "titles/t1.png") and film["shots"][1]["move"] == "push"
    assert film["size"] == [1920, 1080] and "stills_film.py" in calls[0][-2]
    with pytest.raises(SystemExit):
        pixar.main(SimpleNamespace(spec=str(ep.dir / "episode.toml"), phase="clips", plan=False, redo=None, only=None, dry_run=True))
