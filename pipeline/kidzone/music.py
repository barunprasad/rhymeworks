"""Music: songs for listening (no film). A track is a folder in HOME/music/<slug>/:

  track.toml        [track] title, lang, style (the ACE caption, sent exactly as written), bpm, seconds, guide take +
                    strength, picked take, cover, uploaded · [cover] prompt
  lyrics.txt        [Section] tags, one sung line per line
  takes/take_N.wav  every take, with takes/takes.json (how each was made: sample / full / fix of another take)
  cover/cand_S.png  square cover options (FLUX), the picked one in [track] cover
  export/<title>.m4a  the finished file for YouTube Music (mastered, AAC 256k, title/artist/album/lyrics/cover inside)

The artist and album default to HOME/music/music.toml [music] artist / album.

  kidzone music <slug> takes [--n 2] [--seconds 60]
  kidzone music <slug> fix --take take_3.wav --start 288 [--end 300] [--n 3] [--words "…"]
  kidzone music <slug> cover [--n 4]
  kidzone music <slug> export

Song notes (learned on the Gayatri takes):
- The 5Hz LM rewrites the caption before generating unless use_cot_caption is off; the rewrite dropped "female". Off here.
- A guide take (reference audio) steers the voice and arrangement more than any words in the caption.
- "Fix a part" is ACE repaint: only start..end is redrawn; the result is joined onto the original with 1 s crossfades,
  so everything outside the part stays exactly as it was.
"""

import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
import tomllib
import urllib.request
from pathlib import Path

from . import paths
from .core import AUDIO_ENV, IMAGE_ENV, OFFLINE, TOOLS, log, slugify, wait_ollama_unloaded

FLUX = ["--model", "mflux-community/flux2-klein-4b-mflux-q4", "--base-model", "flux2-klein-4b", "--steps", "4"]
LANGS = {"en": "English", "hi": "Hindi / Sanskrit"}   # ACE vocal_language (Sanskrit is sung best as "hi")
# No "album cover" (invites lettering) and no "no text" (FLUX has no negative prompt: naming text can summon it).
COVER_STYLE = "Square image, perfectly symmetrical composition centred on one radiant subject, deep space-blue and gold palette."
COVER_LOOK = ("Luminous visionary digital art, painterly and dreamlike, volumetric golden light, glowing thin golden light-lines, "
              "sparkling particles, rich deep blues against radiant gold, highly polished.")
SAMPLE_SECONDS = 60


def root() -> Path:
    return paths.HOME / "music"


def track_dir(slug: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", slug):
        raise ValueError(f"bad track name {slug!r}")
    return root() / slug


# ---------------------------------------------------------------- files

def _dump(tables: dict[str, dict]) -> str:
    """A flat TOML writer for track.toml / music.toml (strings, numbers, booleans; None leaves the key out)."""
    out = []
    for name, fields in tables.items():
        out.append(f"[{name}]")
        out += [f"{k} = {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items() if v is not None]
        out.append("")
    return "\n".join(out)


def settings() -> dict:
    f = root() / "music.toml"
    m = tomllib.loads(f.read_text()).get("music", {}) if f.exists() else {}
    return {"artist": m.get("artist", ""), "album": m.get("album", "")}


def save_settings(**kw) -> dict:
    s = settings() | {k: v.strip() for k, v in kw.items() if v is not None}
    root().mkdir(parents=True, exist_ok=True)
    tmp = root() / ".music.toml.tmp"
    tmp.write_text(_dump({"music": s}))
    tmp.replace(root() / "music.toml")
    return s


def load(slug: str) -> dict:
    f = track_dir(slug) / "track.toml"
    if not f.exists():
        raise FileNotFoundError(f"no track {slug}")
    data = tomllib.loads(f.read_text())
    return {"track": data.get("track", {}), "cover": data.get("cover", {})}


def save(slug: str, data: dict) -> None:
    text = _dump({"track": data["track"], "cover": data.get("cover", {})})
    tomllib.loads(text)   # never write a file we can't read back
    tmp = track_dir(slug) / ".track.toml.tmp"
    tmp.write_text(text)
    tmp.replace(track_dir(slug) / "track.toml")


def update(slug: str, track: dict | None = None, cover: dict | None = None) -> dict:
    data = load(slug)
    for k, v in (track or {}).items():
        data["track"][k] = v
    for k, v in (cover or {}).items():
        data["cover"][k] = v
    data["track"] = {k: v for k, v in data["track"].items() if v is not None}
    save(slug, data)
    return data


def lyrics(slug: str) -> str:
    f = track_dir(slug) / "lyrics.txt"
    return f.read_text().strip() if f.exists() else ""


def save_lyrics(slug: str, text: str) -> None:
    (track_dir(slug) / "lyrics.txt").write_text(text.strip() + "\n")


def create(title: str, lang: str = "en", style: str = "", bpm: int = 120, seconds: int = 240, words: str = "") -> str:
    if not title.strip():
        raise ValueError("give the song a title")
    if lang not in LANGS:
        raise ValueError(f"language must be one of {', '.join(LANGS)}")
    base = slugify(title)[:48] or "song"
    slug, k = base, 2
    while (root() / slug).exists():
        slug, k = f"{base}-{k}", k + 1
    d = track_dir(slug)
    (d / "takes").mkdir(parents=True)
    save(slug, {"track": {"title": title.strip(), "lang": lang, "style": style.strip(), "bpm": int(bpm), "seconds": int(seconds),
                          "uploaded": False}, "cover": {}})
    save_lyrics(slug, words)
    return slug


def takes_meta(slug: str) -> list[dict]:
    f = track_dir(slug) / "takes" / "takes.json"
    return json.loads(f.read_text()) if f.exists() else []


def _add_take(slug: str, row: dict) -> None:
    rows = [r for r in takes_meta(slug) if r["name"] != row["name"]] + [row]
    f = track_dir(slug) / "takes" / "takes.json"
    f.write_text(json.dumps(rows, ensure_ascii=False, indent=1))


def _next_take(slug: str) -> int:
    d = track_dir(slug) / "takes"
    nums = [int(m.group(1)) for p in d.glob("take_*.wav") if (m := re.fullmatch(r"take_(\d+)", p.stem))]
    return max(nums, default=0) + 1


def tracks() -> list[str]:
    return sorted(p.parent.name for p in root().glob("*/track.toml")) if root().exists() else []


def sample_lyrics(text: str) -> str:
    """The start of the song up to and including the first chorus or drop (at most 4 sections): enough for 60 s."""
    out, sections = [], 0
    for line in text.splitlines():
        tag = re.fullmatch(r"\s*\[(.+?)\]\s*", line)
        if tag:
            if sections and re.search(r"chorus|drop", out_tag, re.I) and not re.match(r"\s*pre", out_tag, re.I):   # not a Pre-Chorus
                break
            sections += 1
            out_tag = tag.group(1)
            if sections > 4:
                break
        out.append(line)
    return "\n".join(out).strip() + "\n"


# ---------------------------------------------------------------- ACE-Step

def _tmp_copy(src: Path) -> str:
    dst = Path(tempfile.gettempdir()) / f"rw_music_{os.getpid()}_{src.name}"   # the ACE server only reads the temp folder
    shutil.copy(src, dst)
    return str(dst)


def _ace(out: Path, body: dict) -> dict:
    from .stages.song import API, _post
    task = _post("/release_task", {"batch_size": 1, "audio_format": "wav", "use_random_seed": False} | body)
    while True:
        time.sleep(3)
        res = _post("/query_result", {"task_id_list": [task["task_id"]]})[0]
        if res["status"] in (1, 2):
            break
    if res["status"] == 2:
        raise RuntimeError(f"ACE-Step failed: {res.get('result')}")
    item = json.loads(res["result"])[0]
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.name}")
    urllib.request.urlretrieve(API + item["file"], tmp)
    tmp.replace(out)
    return item


def _guide(slug: str, t: dict) -> tuple[str | None, float | None]:
    g = t.get("guide")
    if not g:
        return None, None
    p = (track_dir(slug) / g) if not Path(g).is_absolute() else Path(g)
    if not p.exists():
        raise SystemExit(f"guide take {g} is missing")
    return _tmp_copy(p), float(t.get("guide_strength", 0.5))


def make_takes(slug: str, n: int = 2, seconds: float | None = None) -> list[Path]:
    from .stages.song import AceServer
    t = load(slug)["track"]
    words = lyrics(slug)
    if not t.get("style"):
        raise SystemExit("write the style (what the band and voice sound like) first")
    full = seconds is None or seconds >= t.get("seconds", 240) - 1
    secs = float(t.get("seconds", 240) if seconds is None else seconds)
    sung = words if full or secs > 120 else sample_lyrics(words)
    ref, strength = _guide(slug, t)
    made = []
    with AceServer():
        for _ in range(n):
            k = _next_take(slug)
            out = track_dir(slug) / "takes" / f"take_{k}.wav"
            seed = random.randint(1000, 999999)
            print(f"key take {k}", flush=True)
            body = {"prompt": t["style"], "lyrics": sung, "vocal_language": t.get("lang", "en"), "bpm": int(t.get("bpm", 120)),
                    "audio_duration": secs, "seed": seed, "thinking": True, "use_cot_caption": False, "use_cot_language": False}
            if ref:
                body |= {"reference_audio_path": ref, "audio_cover_strength": strength}
            _ace(out, body)
            _add_take(slug, {"name": out.name, "n": k, "kind": "full" if full else "sample", "seconds": secs, "seed": seed,
                             "guide": t.get("guide"), "strength": strength, "style": t["style"], "created": time.time()})
            log("music", f"{slug}: {out.name} ({secs:.0f} s, seed {seed})")
            made.append(out)
    return made


def _duration(p: Path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True, check=True).stdout.strip())


def splice(orig: Path, new: Path, start: float, end: float | None, out: Path, xf: float = 1.0) -> None:
    """orig up to `start`, new from start-xf to end+xf, orig again from `end`: 1 s crossfades inside the redrawn part's
    edges, same length and timing as the original."""
    length = _duration(orig)
    a = f"[0]atrim=0:{start:.3f},asetpts=PTS-STARTPTS[a];"
    if end is None or end >= length - xf:
        graph = a + f"[1]atrim=start={start - xf:.3f},asetpts=PTS-STARTPTS[b];[a][b]acrossfade=d={xf}:c1=tri:c2=tri"
    else:
        graph = (a + f"[1]atrim={start - xf:.3f}:{end + xf:.3f},asetpts=PTS-STARTPTS[b];[0]atrim=start={end:.3f},asetpts=PTS-STARTPTS[c];"
                 f"[a][b]acrossfade=d={xf}:c1=tri:c2=tri[ab];[ab][c]acrossfade=d={xf}:c1=tri:c2=tri")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(orig), "-i", str(new), "-filter_complex", graph,
                    "-ar", "48000", "-c:a", "pcm_s16le", str(out)], check=True)


def fix_part(slug: str, take: str, start: float, end: float | None = None, n: int = 3, words: str | None = None) -> list[Path]:
    """Redraw start..end (None = to the end) of a take n times; each result is a new take joined onto the original."""
    from .stages.song import AceServer
    t = load(slug)["track"]
    src = track_dir(slug) / "takes" / take
    if not src.exists():
        raise SystemExit(f"no take {take}")
    length = _duration(src)
    if end is not None and end >= length - 1:
        end = None
    span = (end or length) - start
    if start < 2 or not 3 <= span <= 90:
        raise SystemExit("the part must start after 0:02 and be 3 to 90 seconds long")
    src_tmp = _tmp_copy(src)
    made = []
    with AceServer():
        for _ in range(n):
            k = _next_take(slug)
            out = track_dir(slug) / "takes" / f"take_{k}.wav"
            seed = random.randint(1000, 999999)
            print(f"key take {k}", flush=True)
            raw = out.with_name(f".raw_{out.name}")
            body = {"task_type": "repaint", "src_audio_path": src_tmp, "repainting_start": start, "repainting_end": end if end else -1,
                    "chunk_mask_mode": "explicit", "prompt": t["style"], "lyrics": words.strip() if words and words.strip() else lyrics(slug),
                    "vocal_language": t.get("lang", "en"), "bpm": int(t.get("bpm", 120)), "audio_duration": length, "seed": seed}
            _ace(raw, body)
            splice(src, raw, start, end, out)
            raw.unlink(missing_ok=True)
            _add_take(slug, {"name": out.name, "n": k, "kind": "fix", "seconds": round(length, 1), "seed": seed,
                             "from": take, "start": start, "end": end, "words": words or None, "created": time.time()})
            log("music", f"{slug}: {out.name} = {take} with {start:.0f}s–{'end' if end is None else f'{end:.0f}s'} redrawn")
            made.append(out)
    return made


# ---------------------------------------------------------------- cover + export

def make_covers(slug: str, n: int = 4) -> list[Path]:
    data = load(slug)
    prompt = (data["cover"].get("prompt") or "").strip()
    if not prompt:
        raise SystemExit("describe the cover picture first")
    wait_ollama_unloaded()
    d = track_dir(slug) / "cover"
    d.mkdir(exist_ok=True)
    made = []
    for _ in range(n):
        seed = random.randint(1000, 99999)
        out = d / f"cand_{seed}.png"
        print(f"key cover {seed}", flush=True)
        res = subprocess.run(["uv", "run", "--project", str(IMAGE_ENV), "mflux-generate-flux2", *FLUX, "--prompt", f"{COVER_STYLE} {prompt} {COVER_LOOK}",
                              "--width", "1024", "--height", "1024", "--seed", str(seed), "--output", str(out)],
                             capture_output=True, text=True, env={**os.environ, "HF_HUB_OFFLINE": "1", "AGX_RELAX_CDM_CTXSTORE_TIMEOUT": "1"})
        if res.returncode or not out.exists():
            raise RuntimeError(f"FLUX failed: {(res.stderr or res.stdout)[-800:]}")
        made.append(out)
        book = d / "prompts.json"   # which words made which option (to redraw a design you like)
        seen = json.loads(book.read_text()) if book.exists() else {}
        book.write_text(json.dumps(seen | {out.name: {"prompt": prompt, "seed": seed}}, ensure_ascii=False, indent=1))
    log("music", f"{slug}: {len(made)} cover options")
    return made


def export_name(title: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\- ]+", "", title, flags=re.UNICODE)).strip() or "song"


def export(slug: str) -> Path:
    """The picked take, mastered (tone kept; −14 LUFS, true peak about −1.3 dB) → export/<title>.flac (lossless, 24-bit: YouTube Music
    re-encodes every upload, so it should start from the full-quality sound), with the title, artist, album, lyrics and cover
    inside so YouTube Music shows them."""
    data = load(slug)
    t = data["track"]
    if not t.get("take"):
        raise SystemExit("pick a take first")
    src = track_dir(slug) / "takes" / t["take"]
    if not src.exists():
        raise SystemExit(f"the picked take {t['take']} is missing")
    s = settings()
    out_dir = track_dir(slug) / "export"
    out_dir.mkdir(exist_ok=True)
    for old in [*out_dir.glob("*.m4a"), *out_dir.glob("*.flac")]:   # one file per track: a renamed song or an older M4A must not stay behind
        old.unlink()
    out = out_dir / f"{export_name(t['title'])}.flac"
    with tempfile.TemporaryDirectory() as tmp:
        tmpd = Path(tmp)
        print("key master", flush=True)
        subprocess.run(["uv", "run", "--project", str(AUDIO_ENV), "python", str(TOOLS / "polish.py"), str(src), str(tmpd / "master.wav"),
                        json.dumps({"target": None, "glue": False, "lufs": -14})], check=True, capture_output=True, env=OFFLINE)
        print("key file", flush=True)
        meta = {"title": t["title"], "artist": t.get("artist") or s["artist"], "album_artist": t.get("artist") or s["artist"],
                "album": t.get("album") or s["album"] or t["title"], "date": time.strftime("%Y"), "lyrics": lyrics(slug)}
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(tmpd / "master.wav")]
        cover = track_dir(slug) / t["cover"] if t.get("cover") else None
        if cover and cover.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(cover), "-vf", "scale=1000:1000", "-q:v", "2", str(tmpd / "cover.jpg")], check=True)
            cmd += ["-i", str(tmpd / "cover.jpg"), "-map", "0:a", "-map", "1:v", "-c:v", "copy", "-disposition:v", "attached_pic"]
        cmd += ["-c:a", "flac", "-sample_fmt", "s32", "-bits_per_raw_sample", "24", "-compression_level", "8"]
        for k, v in meta.items():
            if v:
                cmd += ["-metadata", f"{k}={v}"]
        tmp_out = tmpd / "out.flac"
        subprocess.run(cmd + [str(tmp_out)], check=True)
        shutil.copy(tmp_out, out)
    update(slug, {"exported": f"export/{out.name}", "exported_take": t["take"]})
    log("music", f"{slug}: → {paths.rel(out)}")
    return out


def main(args) -> None:
    if args.action == "takes":
        make_takes(args.slug, args.n, args.seconds)
    elif args.action == "fix":
        fix_part(args.slug, args.take, args.start, args.end, args.n, args.words)
    elif args.action == "cover":
        make_covers(args.slug, args.n)
    elif args.action == "export":
        export(args.slug)
