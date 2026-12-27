// One shared audio player for a page of takes/samples: tapping another one stops the first. Pausing keeps the place, and
// the current one gets a seek bar (SeekBar) so a long take can be dragged instead of waited through.
import { useEffect, useRef, useState } from "react";

export function useAudio() {
  const el = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  const [current, setCurrent] = useState<string | null>(null);   // loaded (playing or paused)
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  useEffect(() => {
    const a = new Audio();
    a.preload = "none";
    const tick = () => setTime(a.currentTime);
    const meta = () => setDuration(Number.isFinite(a.duration) ? a.duration : 0);
    const end = () => { setPlaying(null); setTime(0); a.currentTime = 0; };
    a.addEventListener("timeupdate", tick);
    a.addEventListener("seeked", tick);
    a.addEventListener("loadedmetadata", meta);
    a.addEventListener("durationchange", meta);
    a.addEventListener("ended", end);
    el.current = a;
    return () => {
      a.pause();
      a.removeEventListener("timeupdate", tick); a.removeEventListener("seeked", tick);
      a.removeEventListener("loadedmetadata", meta); a.removeEventListener("durationchange", meta); a.removeEventListener("ended", end);
    };
  }, []);
  const toggle = (url: string) => {
    const a = el.current;
    if (!a) return;
    if (playing === url) { a.pause(); setPlaying(null); return; }
    if (current !== url) {   // a different one starts from the beginning; the same one resumes where it paused
      a.src = url;
      setCurrent(url); setTime(0); setDuration(0);
    }
    a.play().then(() => setPlaying(url)).catch(() => setPlaying(null));
  };
  const seek = (t: number) => {
    const a = el.current;
    if (!a) return;
    a.currentTime = t;
    setTime(t);
  };
  const stop = () => { el.current?.pause(); setPlaying(null); };
  const progress = duration ? time / duration : 0;
  return { playing, current, time, duration, progress, toggle, seek, stop };
}

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** The thin progress bar of a take; for the loaded one it becomes a draggable seek slider with times. */
export function SeekBar({ audio, url, label }: { audio: ReturnType<typeof useAudio>; url: string; label: string }) {
  if (audio.current !== url || !audio.duration) {
    return <div className="bar" style={{ height: 5 }} aria-hidden="true"><span style={{ width: audio.current === url ? `${audio.progress * 100}%` : 0 }} /></div>;
  }
  return (
    <div className="seek row" style={{ gap: 8, flexWrap: "nowrap" }}>
      <input type="range" min={0} max={audio.duration} step={0.1} value={Math.min(audio.time, audio.duration)}
        onChange={(e) => audio.seek(Number(e.target.value))} aria-label={`Seek ${label}`}
        aria-valuetext={`${clock(audio.time)} of ${clock(audio.duration)}`}
        style={{ "--fill": `${audio.progress * 100}%` } as React.CSSProperties} />
      <span className="small muted" style={{ flex: "none", fontVariantNumeric: "tabular-nums" }}>{clock(audio.time)} / {clock(audio.duration)}</span>
    </div>
  );
}

export const PlayIcon = ({ on }: { on: boolean }) => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    {on ? <path d="M6 5h4v14H6zM14 5h4v14h-4z" /> : <path d="M7 4v16l13-8z" />}
  </svg>
);
