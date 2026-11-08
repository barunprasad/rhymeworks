"""Re-cut an episode's clips to where each lyric line is ACTUALLY sung (measured with Whisper), not to the fixed shot grid.

ACE-Step often sings choruses twice as fast as verses and leaves instrumental gaps, so a fixed "one line = N seconds" grid
drifts. Given the measured start of every sung line, each shot is placed from its line's start to the next line's start:
a clip is gently retimed to fit (0.8×–1.35× speed), trimmed when the line is short, and when a line runs much longer than
its clip the remainder is filled with an optional extra clip (e.g. an animated still) or a held last frame.

Plan (JSON):
  {"episode": "<episode dir>", "song": "song/master_en.wav", "out": "ayodhya_lights_up_en.mp4", "fps": 24,
   "end": 142.5,                                       # film end (music fades over the last 1.5 s)
   "segments": [{"clip": "clips/s36.mp4", "start": 0.0}, ..., {"clip": "stills_fix/fill.mp4", "start": 106.9}]}
  Each segment runs until the next segment's start (the last until "end").
Usage: python retime_film.py plan.json
"""

import json
import subprocess
import sys
from pathlib import Path

SLOW, FAST = 1.35, 0.8      # most a clip is slowed / sped up to fit its line


def probe(p: Path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True).stdout.strip())


def main() -> None:
    plan = json.loads(Path(sys.argv[1]).read_text())
    ep = Path(plan["episode"]).expanduser()
    fps, end = int(plan.get("fps", 24)), float(plan["end"])
    segs = plan["segments"]
    tmp = ep / "_retime"
    tmp.mkdir(exist_ok=True)
    lines = []
    for i, s in enumerate(segs):
        dur = (segs[i + 1]["start"] if i + 1 < len(segs) else end) - s["start"]
        clip = ep / s["clip"]
        c = probe(clip)
        f = min(SLOW, max(FAST, dur / c))                    # playback stretch factor for this clip
        out = tmp / f"{i:03d}.mp4"
        frames = round(dur * fps)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(clip), "-vf",
                        f"setpts={f:.4f}*PTS,fps={fps},scale=1280:720,tpad=stop_mode=clone:stop_duration={max(0.0, dur - c * f) + 1:.2f}",
                        "-frames:v", str(frames), "-an", "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", str(out)], check=True)
        lines.append(f"file '{out}'")
        print(f"{s['clip']:28s} {s['start']:7.2f}s  {dur:5.2f}s  ×{f:.2f}" + ("  (+hold)" if dur > c * f + 0.05 else ""), flush=True)
    (tmp / "list.txt").write_text("\n".join(lines) + "\n")
    video = tmp / "video.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"), "-c", "copy", str(video)], check=True)
    out = ep / plan["out"]
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(video), "-i", str(ep / plan["song"]), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-af", f"afade=t=out:st={end - 1.5:.2f}:d=1.5", "-t", f"{end:.2f}",
                    "-movflags", "+faststart", str(out)], check=True)
    print(f"→ {out} ({probe(out):.1f}s)")


if __name__ == "__main__":
    main()
