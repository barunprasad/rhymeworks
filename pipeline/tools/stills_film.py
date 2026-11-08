"""Stills film: turn still pictures + a song into a living film, without a video model.

Every picture gets a slow camera move (push in, pull out, pan, rise) and layered light effects drawn per frame: a moving
lens flare, god rays, drifting golden dust, rising sparks, falling petals, diya bokeh, a warm light leak and a soft
vignette. Shots dissolve into each other. Frames are drawn with Pillow + numpy and piped to ffmpeg (H.264 + the song).

Spec (JSON):
  {"audio": "song.wav", "audio_start": 0, "fps": 30, "size": [1920, 1080], "xfade": 0.6, "out": "film.mp4",
   "shots": [{"image": "a.png", "dur": 4.0, "move": "push", "fx": ["dust", "flare"], "warm": 0.3,
              "title": "title.png"}, ...]}
  move: push | pull | left | right | rise | fall | still        fx: dust sparks petals bokeh flare rays leak
  gentle: true for devotional / deity shots: half the camera movement, softer and fewer particles, a calmer flare.
  title: optional transparent PNG (e.g. lettered with text.swift) faded in over the shot.

Usage (image env): uv run --project spikes/envs/image python pipeline/tools/stills_film.py spec.json
"""

import json
import math
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

MARGIN = 1.14   # pictures are scaled to this × the frame so moves never show an edge


def ease(t: float) -> float:
    return t * t * (3 - 2 * t)


class Shot:
    def __init__(self, spec: dict, base: Path, W: int, H: int, seed: int):
        self.dur, self.move = float(spec["dur"]), spec.get("move", "push")
        self.fx, self.warm = spec.get("fx", ["dust"]), float(spec.get("warm", 0.25))
        self.gentle = bool(spec.get("gentle"))
        self.amount = 0.045 if self.gentle else 0.09     # how far the camera travels
        im = Image.open(base / spec["image"]).convert("RGB")
        k = max(W * MARGIN / im.width, H * MARGIN / im.height)
        self.img = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        self.W, self.H = W, H
        self.title = Image.open(base / spec["title"]).convert("RGBA") if spec.get("title") else None
        rnd = random.Random(seed)
        # particles: (x, y, size, speed, phase, kind)
        self.dust = [(rnd.random(), rnd.random(), rnd.uniform(1.0, 3.2), rnd.uniform(0.01, 0.04), rnd.random() * 6.3) for _ in range(140)]
        self.sparks = [(rnd.random(), rnd.random(), rnd.uniform(1.5, 3.5), rnd.uniform(0.08, 0.2), rnd.random() * 6.3) for _ in range(60)]
        self.petals = [(rnd.random(), rnd.random(), rnd.uniform(7, 14), rnd.uniform(0.06, 0.13), rnd.random() * 6.3) for _ in range(28)]
        self.bokeh = [(rnd.random(), rnd.uniform(0.45, 1.0), rnd.uniform(18, 46), rnd.uniform(0.004, 0.012), rnd.random() * 6.3) for _ in range(22)]
        self.flare_from = (rnd.uniform(0.1, 0.35), rnd.uniform(0.08, 0.25))
        self.flare_to = (rnd.uniform(0.65, 0.9), rnd.uniform(0.1, 0.3))

    def camera(self, t: float) -> Image.Image:
        """The picture cropped for time t (0..1) of the shot."""
        e = ease(t)
        iw, ih = self.img.size
        z = {"push": 1 + self.amount * e, "pull": 1 + self.amount * (1 - e)}.get(self.move, 1.04)
        cw = min(iw, ih * self.W / self.H) / MARGIN / z   # a frame-shaped window, smaller as we push in
        ch = cw * self.H / self.W
        sx, sy = (iw - cw) / 2, (ih - ch) / 2
        reach = 0.45 if self.gentle else 0.9
        dx = {"left": 1 - 2 * e, "right": -1 + 2 * e}.get(self.move, 0) * sx * reach
        dy = {"rise": 1 - 2 * e, "fall": -1 + 2 * e}.get(self.move, 0) * sy * reach
        x0, y0 = sx + dx, sy + dy
        return self.img.transform((self.W, self.H), Image.EXTENT, (x0, y0, x0 + cw, y0 + ch), Image.BICUBIC)

    def effects(self, frame: Image.Image, t: float, sec: float) -> Image.Image:
        W, H = self.W, self.H
        glow = Image.new("RGB", (W, H))
        d = ImageDraw.Draw(glow)
        if "dust" in self.fx:
            for x, y, s, v, ph in self.dust:
                px = (x + 0.02 * math.sin(sec * 0.6 + ph)) * W
                py = ((y - v * sec) % 1.0) * H
                a = int(150 * (0.5 + 0.5 * math.sin(sec * 2 + ph)))
                d.ellipse((px - s, py - s, px + s, py + s), fill=(a, int(a * 0.8), int(a * 0.35)))
        if "sparks" in self.fx:
            for x, y, s, v, ph in self.sparks:
                py = ((y - v * sec) % 1.0) * H
                px = (x + 0.015 * math.sin(sec * 3 + ph)) * W
                a = int(255 * (0.4 + 0.6 * abs(math.sin(sec * 5 + ph))))
                d.ellipse((px - s, py - s, px + s, py + s), fill=(a, int(a * 0.62), int(a * 0.18)))
        if "bokeh" in self.fx:
            for x, y, r, v, ph in self.bokeh:
                px = ((x + v * sec) % 1.0) * W
                py = y * H
                a = int(70 * (0.6 + 0.4 * math.sin(sec + ph)))
                d.ellipse((px - r, py - r, px + r, py + r), fill=(a, int(a * 0.7), int(a * 0.3)))
        if any(f in self.fx for f in ("dust", "sparks", "bokeh")):
            glow = glow.filter(ImageFilter.GaussianBlur(1.6))
        g = np.asarray(glow, dtype=np.float32)
        # lens flare drifting across the top, with rays
        if "flare" in self.fx or "rays" in self.fx:
            fx_ = self.flare_from[0] + (self.flare_to[0] - self.flare_from[0]) * ease(t)
            fy_ = self.flare_from[1] + (self.flare_to[1] - self.flare_from[1]) * ease(t)
            cx, cy = fx_ * W, fy_ * H
            yy, xx = np.mgrid[0:H:4, 0:W:4].astype(np.float32)
            dist = np.hypot(xx - cx, yy - cy)
            core = np.exp(-(dist / (W * 0.09)) ** 2) * 0.9 + np.exp(-(dist / (W * 0.33)) ** 2) * 0.25
            if "rays" in self.fx:
                ang = np.arctan2(yy - cy, xx - cx)
                core += (0.5 + 0.5 * np.cos(ang * 5 + sec * 0.1)) ** 2 * np.exp(-dist / (W * 0.45)) * 0.14   # wide, faint beams
            small = (np.clip(core, 0, 1.0) * 255).astype(np.uint8)   # cap first: 1.2 * 255 wrapped round to a dark hole
            lay = np.asarray(Image.fromarray(small).filter(ImageFilter.GaussianBlur(6)).resize((W, H), Image.BICUBIC), dtype=np.float32)[..., None]
            g += lay * np.array([1.0, 0.82, 0.55], np.float32)
            # ghost discs along the flare axis
            gd = Image.new("RGB", (W, H)); gdd = ImageDraw.Draw(gd)
            for k, (s, col) in enumerate([(0.55, (70, 48, 22)), (0.85, (60, 42, 26)), (1.25, (54, 36, 30))]):   # warm, soft ghosts
                gx, gy = W / 2 + (W / 2 - cx) * s, H / 2 + (H / 2 - cy) * s
                r = 30 + 30 * k
                gdd.ellipse((gx - r, gy - r, gx + r, gy + r), fill=col)
            g += np.asarray(gd.filter(ImageFilter.GaussianBlur(28)), dtype=np.float32) * 0.3
        if "petals" in self.fx:
            pl = Image.new("RGBA", (W, H)); pd = ImageDraw.Draw(pl)
            for x, y, s, v, ph in self.petals:
                py = ((y + v * sec) % 1.1 - 0.05) * H
                px = (x + 0.05 * math.sin(sec * 1.3 + ph)) * W
                w = s * (0.6 + 0.4 * abs(math.sin(sec * 2 + ph)))
                pd.ellipse((px - w, py - s * 0.55, px + w, py + s * 0.55), fill=(255, 150 + int(40 * math.sin(ph)), 30, 225))
            frame = frame.convert("RGBA"); frame.alpha_composite(pl); frame = frame.convert("RGB")
        f = np.asarray(frame, dtype=np.float32)
        if self.gentle:
            g *= 0.6                                                    # calmer light on devotional shots
        out = 255 - (255 - f) * (255 - np.clip(g, 0, 255)) / 255   # screen blend: light only ever adds
        # warm light leak from one side + vignette
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        if "leak" in self.fx or self.warm:
            leak = np.clip(1 - xx / (W * 0.55), 0, 1) ** 2 * (0.5 + 0.5 * math.sin(sec * 0.4)) * self.warm
            out += leak[..., None] * np.array([90, 45, 10], np.float32)
        vig = 1 - 0.35 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) ** 1.4
        out *= np.clip(vig, 0.55, 1)[..., None]
        img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
        if self.title:
            a = min(1.0, max(0.0, (t * self.dur - 0.4) / 0.8)) * min(1.0, max(0.0, (self.dur * (1 - t) - 0.2) / 0.6))
            if a > 0:
                tt = self.title.copy(); tt.putalpha(tt.split()[3].point(lambda v: int(v * a)))
                img = img.convert("RGBA"); img.alpha_composite(tt, ((W - tt.width) // 2, int(H * 0.12))); img = img.convert("RGB")
        return img

    def frame(self, t: float, sec: float) -> Image.Image:
        return self.effects(self.camera(t), t, sec)


def main() -> None:
    spec_path = Path(sys.argv[1])
    spec = json.loads(spec_path.read_text())
    base = spec_path.parent
    W, H = spec.get("size", [1920, 1080])
    fps, xf = int(spec.get("fps", 30)), float(spec.get("xfade", 0.6))
    shots = [Shot(s, base, W, H, i * 7919 + 1) for i, s in enumerate(spec["shots"])]
    total = sum(s.dur for s in shots)
    out = base / spec.get("out", "film.mp4")
    ff = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
                           "-i", "-", "-ss", str(spec.get("audio_start", 0)), "-t", f"{total:.3f}", "-i", str(base / spec["audio"]),
                           "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2", "-af", f"afade=t=out:st={max(0, total - 1.5):.3f}:d=1.5", "-movflags", "+faststart",
                           "-shortest", str(out)], stdin=subprocess.PIPE)
    starts = np.cumsum([0] + [s.dur for s in shots[:-1]])
    n = int(round(total * fps))
    for i in range(n):
        sec = i / fps
        k = int(np.searchsorted(starts, sec, side="right") - 1)
        s, local = shots[k], sec - starts[k]
        img = s.frame(min(1, local / s.dur), sec)
        if k + 1 < len(shots) and s.dur - local < xf:           # dissolve into the next shot
            nxt = shots[k + 1]
            a = 1 - (s.dur - local) / xf
            img = Image.blend(img, nxt.frame(0, sec), ease(a))
        ff.stdin.write(img.tobytes())
        if i % (fps * 5) == 0:
            print(f"  {sec:5.1f}/{total:.1f} s", flush=True)
    ff.stdin.close()
    ff.wait()
    print(out)


if __name__ == "__main__":
    main()
