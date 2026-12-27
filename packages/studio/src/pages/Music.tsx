// Music: songs for listening, no film (HOME/music). Library of album tiles → a track: takes (listen, seek, pick, fix a
// part, use one as the guide), style and lyrics, a square cover, and the finished file for YouTube Music.
import { useEffect, useState } from "react";
import { api, fmtTime, useLoad, type MusicTake, type TrackDetail, type TrackSummary } from "../api";
import { go, href } from "../router";
import { ErrorNote } from "../components/bits";
import { PlayIcon, SeekBar, useAudio } from "../components/useAudio";
import { JobBar } from "./Episode";

const LIVE = ["music", "job", "output"];
const clean = (e: unknown) => (e as Error).message.replace(/^\w+ \S+: /, "");
/** "4:48" or "288" → seconds; "" → null */
export function parseTime(s: string): number | null {
  const t = s.trim();
  if (!t) return null;
  const m = t.match(/^(\d+):(\d{1,2}(?:\.\d+)?)$/);
  if (m) return Number(m[1]) * 60 + Number(m[2]);
  return /^\d+(\.\d+)?$/.test(t) ? Number(t) : NaN;
}
const STYLE_HINT = "uplifting stadium rock anthem: a huge live drum kit, a driving bass guitar locked to the kick, big guitars; " +
  "one powerful female lead singer with a bright, clear voice, a big choir on the choruses, euphoric and empowering";

function Cover({ url, title, size }: { url: string | null; title: string; size?: number }) {
  const style = { width: size ?? "100%", aspectRatio: "1", borderRadius: 14, display: "block", objectFit: "cover" as const, maxWidth: "100%" };
  return url ? <img src={url} alt="" style={style} />
    : <span aria-hidden="true" style={{ ...style, display: "grid", placeItems: "center", background: "linear-gradient(135deg, var(--panel-2), var(--panel))",
        color: "var(--faint)", fontFamily: '"Baloo 2", sans-serif', fontWeight: 800, fontSize: size ? size / 2.4 : 44 }}>{title.slice(0, 1).toUpperCase()}</span>;
}

function status(t: TrackSummary): [string, string] {
  if (t.jobs.length) return ["Working…", "go"];
  if (t.uploaded) return ["Uploaded", "go"];
  if (t.exported && !t.export_stale) return ["File ready", "gate"];
  if (t.take) return ["Make the file", ""];
  return [t.takes ? `${t.takes} takes · pick one` : "No takes yet", ""];
}

/* ---------------------------------------------------------------- library */

export function MusicPage() {
  const ls = useLoad(api.music, [], LIVE);
  const audio = useAudio();
  const [edit, setEdit] = useState(false);
  const d = ls.data;
  if (!d) return <ErrorNote msg={ls.error} />;
  const tracks = [...d.tracks].sort((a, b) => (b.updated ?? 0) - (a.updated ?? 0));
  return (
    <>
      <header className="row between">
        <div>
          <h1>Music</h1>
          <p className="muted small" style={{ margin: "4px 0 0" }}>Songs for listening, no film. Finished files go to YouTube Music.</p>
        </div>
        <a className="btn btn-go" href={href("music", "new")}>New song</a>
      </header>
      <section className="card pad col" style={{ gap: 8 }}>
        <div className="row between" style={{ flexWrap: "nowrap", gap: 10 }}>
          <span className="col" style={{ gap: 2, minWidth: 0 }}>
            <span className="label">ARTIST · ALBUM</span>
            <span style={{ overflowWrap: "anywhere" }}>{d.artist || <span className="faint">No artist name yet</span>} · {d.album || <span className="faint">each song is its own single</span>}</span>
          </span>
          <button className="btn" onClick={() => setEdit(!edit)} aria-expanded={edit}>{edit ? "Close" : "Edit"}</button>
        </div>
        {edit && <ArtistForm artist={d.artist} album={d.album} onSaved={() => { setEdit(false); ls.reload(); }} />}
      </section>
      {tracks.length === 0 && <div className="empty">No songs yet. Start one with New song.</div>}
      <div className="grid-tiles">
        {tracks.map((t) => {
          const src = t.exported ?? t.take_url;
          const on = !!src && audio.playing === src;
          const [label, tone] = status(t);
          return (
            <div key={t.slug} className="col" style={{ gap: 6 }}>
              <span style={{ position: "relative", display: "block" }}>
                <a href={href("music", t.slug)} aria-label={`Open ${t.title}`}><Cover url={t.cover} title={t.title} /></a>
                <span className={`tag ${tone}`} style={{ position: "absolute", top: 8, left: 8 }}>{label}</span>
                {src && <button onClick={() => audio.toggle(src)} aria-label={`${on ? "Pause" : "Play"} ${t.title}`}
                  style={{ position: "absolute", right: 8, bottom: 8, width: 44, height: 44, borderRadius: 22, border: 0, display: "grid", placeItems: "center",
                    cursor: "pointer", background: on ? "var(--go)" : "rgba(10,12,14,.78)", color: on ? "var(--go-ink)" : "#fff" }}><PlayIcon on={on} /></button>}
              </span>
              <a href={href("music", t.slug)} style={{ color: "var(--text)", fontWeight: 700, fontSize: 14.5, lineHeight: 1.25 }}>{t.title}</a>
              <span className="muted small" style={{ marginTop: -3 }}>{t.artist || "No artist"}{t.lang === "hi" ? " · Hindi / Sanskrit" : ""}</span>
              {on && src && <SeekBar audio={audio} url={src} label={t.title} />}
            </div>
          );
        })}
      </div>
    </>
  );
}

function ArtistForm({ artist, album, onSaved }: { artist: string; album: string; onSaved: () => void }) {
  const [a, setA] = useState(artist);
  const [b, setB] = useState(album);
  const [err, setErr] = useState<string | null>(null);
  return (
    <div className="col" style={{ gap: 10 }}>
      <label className="col" style={{ gap: 6 }}><span className="label">ARTIST NAME (SHOWS IN YOUR MUSIC APP)</span>
        <input className="input" value={a} onChange={(e) => setA(e.target.value)} placeholder="Your artist name" /></label>
      <label className="col" style={{ gap: 6 }}><span className="label">ALBUM (OPTIONAL)</span>
        <input className="input" value={b} onChange={(e) => setB(e.target.value)} placeholder="Blank: every song is its own single" /></label>
      <ErrorNote msg={err} />
      <button className="btn btn-go" style={{ alignSelf: "flex-start" }} onClick={async () => {
        try { await api.musicSettings({ artist: a, album: b }); onSaved(); } catch (e) { setErr(clean(e)); }
      }}>Save</button>
    </div>
  );
}

/* ---------------------------------------------------------------- new song */

export function NewTrackPage() {
  const [f, setF] = useState({ title: "", lang: "en", style: STYLE_HINT, bpm: 128, length: "4:00", lyrics: "" });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const create = async () => {
    const seconds = parseTime(f.length);
    if (!seconds || Number.isNaN(seconds)) { setErr("Length like 4:00"); return; }
    setBusy(true); setErr(null);
    try { const t = await api.newTrack({ title: f.title, lang: f.lang, style: f.style, bpm: Number(f.bpm), seconds: Math.round(seconds), lyrics: f.lyrics }); go("music", t.slug); }
    catch (e) { setErr(clean(e)); } finally { setBusy(false); }
  };
  return (
    <div className="col" style={{ gap: 14, maxWidth: 720 }}>
      <h1 className="only-desktop">New song</h1>
      <label className="col" style={{ gap: 6 }}><span className="label">TITLE</span><input className="input" value={f.title} onChange={set("title")} placeholder="Arise" /></label>
      <div className="row" style={{ gap: 12 }}>
        <label className="col" style={{ gap: 6, flex: "1 1 150px" }}><span className="label">SUNG IN</span>
          <select className="select" value={f.lang} onChange={set("lang")}><option value="en">English (a Sanskrit hook is fine)</option><option value="hi">Hindi / Sanskrit</option></select></label>
        <label className="col" style={{ gap: 6, flex: "1 1 90px" }}><span className="label">TEMPO (BPM)</span>
          <input className="input" type="number" inputMode="numeric" min={50} max={200} value={f.bpm} onChange={set("bpm")} /></label>
        <label className="col" style={{ gap: 6, flex: "1 1 90px" }}><span className="label">LENGTH</span>
          <input className="input" inputMode="numeric" value={f.length} onChange={set("length")} placeholder="4:00" /></label>
      </div>
      <label className="col" style={{ gap: 6 }}><span className="label">STYLE · THE BAND AND THE VOICE, SENT TO THE SINGER AS WRITTEN</span>
        <textarea className="textarea" rows={4} value={f.style} onChange={set("style")} style={{ lineHeight: 1.5, resize: "vertical" }} /></label>
      <label className="col" style={{ gap: 6 }}><span className="label">LYRICS · [VERSE] / [CHORUS] TAGS, ONE SUNG LINE PER LINE</span>
        <textarea className="textarea" rows={10} value={f.lyrics} onChange={set("lyrics")} style={{ lineHeight: 1.6, resize: "vertical" }} /></label>
      <span className="faint small">Original or public-domain words only. You can change all of this later.</span>
      <ErrorNote msg={err} />
      <button className="btn btn-go" style={{ alignSelf: "flex-start" }} disabled={busy || !f.title.trim()} onClick={create}>Create the song</button>
    </div>
  );
}

/* ---------------------------------------------------------------- one song */

export function TrackPage({ slug }: { slug: string }) {
  const tr = useLoad(() => api.track(slug), [slug], LIVE, slug);
  const audio = useAudio();
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [fixing, setFixing] = useState<string | null>(null);
  const [setup, setSetup] = useState<boolean | null>(null);
  const d = tr.data;
  if (!d) return <ErrorNote msg={tr.error} />;
  const act = async (f: () => Promise<unknown>) => {
    setBusy(true); setErr(null);
    try { await f(); tr.reload(); } catch (e) { setErr(clean(e)); } finally { setBusy(false); }
  };
  const working = d.jobs.length > 0;
  const takes = [...d.takes].reverse();   // newest first
  const showSetup = setup ?? d.takes.length === 0;

  return (
    <>
      <div className="crumbs only-desktop"><a href={href("music")}>Music</a> / {d.title}</div>
      <header className="row" style={{ gap: 14, flexWrap: "nowrap", alignItems: "center" }}>
        <Cover url={d.cover} title={d.title} size={84} />
        <div className="col" style={{ gap: 2, minWidth: 0 }}>
          <h1 style={{ margin: 0, overflowWrap: "anywhere" }}>{d.title}</h1>
          <span className="muted small">{d.artist || "No artist name yet"}{d.album ? ` · ${d.album}` : ""} · {d.bpm} bpm · {fmtTime(d.seconds)}</span>
        </div>
      </header>
      <ErrorNote msg={err ?? tr.error} />
      {d.jobs.map((j) => <JobBar key={j.id} j={j} />)}

      <section className="col" style={{ gap: 10 }} aria-labelledby="takes">
        <div className="row between"><h2 id="takes" className="section-title">TAKES</h2><span className="faint small">{d.takes.length} · newest first</span></div>
        {d.takes.length === 0 && !working && <div className="empty">No takes yet. Check the style and lyrics below, then make 2 samples (60 s) to hear the direction before full songs.</div>}
        <div className="col" style={{ gap: 10 }}>
          {takes.map((t) => (
            <TakeRow key={t.name} t={t} d={d} audio={audio} busy={busy || working} fixing={fixing === t.name}
              onFix={() => setFixing(fixing === t.name ? null : t.name)} act={act} />
          ))}
        </div>
        <div className="row" style={{ gap: 10 }}>
          <button className="btn" style={{ flex: "1 1 200px", justifyContent: "center", borderStyle: "dashed", minHeight: 48 }} disabled={busy || working || !d.style}
            onClick={() => act(() => api.runTrack(slug, { action: "takes", n: 2, seconds: 60 }))}>2 samples · 60 s · about 3 min</button>
          <button className="btn" style={{ flex: "1 1 200px", justifyContent: "center", borderStyle: "dashed", minHeight: 48 }} disabled={busy || working || !d.style}
            onClick={() => act(() => api.runTrack(slug, { action: "takes", n: 2 }))}>2 full takes · {fmtTime(d.seconds)} · about {Math.max(4, Math.round(d.seconds / 30))} min</button>
        </div>
        {d.guide && <span className="faint small">New takes follow take {d.guide.replace(/\D+/g, "")} as a guide (strength {d.guide_strength}).</span>}
      </section>

      <section className="card" style={{ overflow: "hidden" }}>
        <button className="row between" onClick={() => setSetup(!showSetup)} aria-expanded={showSetup}
          style={{ width: "100%", background: "none", border: 0, padding: "14px 16px", cursor: "pointer", color: "var(--text)", flexWrap: "nowrap" }}>
          <span style={{ fontWeight: 700 }}>Style, lyrics and guide</span>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--faint)" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true"><path d={showSetup ? "M6 15l6-6 6 6" : "M6 9l6 6 6-6"} /></svg>
        </button>
        {showSetup && <TrackSetup d={d} disabled={working} onSaved={tr.reload} setErr={setErr} />}
      </section>

      <CoverSection d={d} busy={busy || working} act={act} />
      <ExportSection d={d} busy={busy || working} act={act} />
    </>
  );
}

function takeLabel(t: MusicTake, length: number): string {
  if (t.kind === "fix") return `Take ${t.from?.replace(/\D+/g, "")} with ${fmtTime(t.start ?? 0)}–${t.end ? fmtTime(t.end) : "end"} redone`;
  if (t.kind === "sample") return `Sample · ${fmtTime(t.seconds ?? 60)}`;
  return `Full · ${fmtTime(t.seconds ?? length)}${t.guide ? ` · guided by take ${t.guide.replace(/\D+/g, "")}` : ""}`;
}

function TakeRow({ t, d, audio, busy, fixing, onFix, act }: {
  t: MusicTake; d: TrackDetail; audio: ReturnType<typeof useAudio>; busy: boolean; fixing: boolean; onFix: () => void; act: (f: () => Promise<unknown>) => void;
}) {
  const on = audio.playing === t.url, picked = d.take === t.name, guide = d.guide === `takes/${t.name}`;
  return (
    <div className="col" style={{ gap: 8, background: "var(--panel)", borderRadius: 14, padding: "10px 12px", border: picked ? "2px solid var(--go)" : "1px solid var(--line)" }}>
      <div className="row" style={{ gap: 10, flexWrap: "nowrap" }}>
        <button onClick={() => audio.toggle(t.url)} aria-label={`${on ? "Pause" : "Play"} take ${t.n}`}
          style={{ flex: "none", width: 44, height: 44, borderRadius: 22, border: 0, display: "grid", placeItems: "center", cursor: "pointer",
            background: on ? "var(--go)" : "var(--panel-2)", color: on ? "var(--go-ink)" : "var(--text)" }}><PlayIcon on={on} /></button>
        <div className="col" style={{ flex: 1, minWidth: 0, gap: 2 }}>
          <span className="row" style={{ gap: 6 }}><b style={{ fontSize: 15 }}>Take {t.n}</b>
            {picked && <span className="pill go">Picked</span>}{guide && <span className="pill idle">Guide</span>}</span>
          <span className="faint small" style={{ overflowWrap: "anywhere" }}>{takeLabel(t, d.seconds)}{t.note ? ` · ${t.note}` : ""}</span>
          <SeekBar audio={audio} url={t.url} label={`take ${t.n}`} />
        </div>
      </div>
      <div className="row" style={{ gap: 8 }}>
        <button className={`btn ${picked ? "btn-soft-go" : ""}`} aria-pressed={picked} disabled={busy}
          onClick={() => act(() => api.patchTrack(d.slug, { take: t.name }))}>{picked ? "Picked" : "Use this take"}</button>
        {t.kind !== "sample" && <button className="btn" aria-expanded={fixing} disabled={busy} onClick={onFix}>Fix a part</button>}
        <button className="btn" disabled={busy} aria-pressed={guide}
          onClick={() => act(() => api.patchTrack(d.slug, { guide: guide ? "" : t.name }))}>{guide ? "Stop guiding" : "Guide new takes"}</button>
      </div>
      {fixing && <FixForm t={t} d={d} audio={audio} act={act} busy={busy} />}
    </div>
  );
}

function FixForm({ t, d, audio, act, busy }: { t: MusicTake; d: TrackDetail; audio: ReturnType<typeof useAudio>; act: (f: () => Promise<unknown>) => void; busy: boolean }) {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [words, setWords] = useState("");
  const [n, setN] = useState(3);
  const start = parseTime(from), end = parseTime(to);
  const length = t.seconds ?? d.seconds;
  const span = start === null || Number.isNaN(start) ? null : (end ?? length) - start;
  const bad = start === null || Number.isNaN(start) || (end !== null && Number.isNaN(end)) || span === null || span < 3 || span > 90 || start < 2;
  const here = audio.current === t.url ? fmtTime(audio.time) : null;
  return (
    <div className="col" style={{ gap: 10, padding: 12, borderRadius: 12, background: "var(--panel-2)" }}>
      <span className="small">Redo just one part (3 to 90 s); everything else stays exactly as it is. Each try becomes a new take.</span>
      <div className="row" style={{ gap: 10, alignItems: "flex-end" }}>
        <label className="col" style={{ gap: 6, flex: "1 1 100px" }}><span className="label">FROM</span>
          <input className="input" inputMode="numeric" value={from} onChange={(e) => setFrom(e.target.value)} placeholder="4:48" /></label>
        <label className="col" style={{ gap: 6, flex: "1 1 100px" }}><span className="label">TO (BLANK = END)</span>
          <input className="input" inputMode="numeric" value={to} onChange={(e) => setTo(e.target.value)} placeholder="end" /></label>
        <label className="col" style={{ gap: 6, flex: "0 1 90px" }}><span className="label">TRIES</span>
          <select className="select" value={n} onChange={(e) => setN(Number(e.target.value))}>{[1, 2, 3, 4].map((k) => <option key={k} value={k}>{k}</option>)}</select></label>
      </div>
      {here && <button className="btn-quiet small" style={{ alignSelf: "flex-start" }} onClick={() => setFrom(here)}>Start from where it's playing ({here})</button>}
      <label className="col" style={{ gap: 6 }}><span className="label">WORDS FOR THIS PART (OPTIONAL)</span>
        <textarea className="textarea" rows={3} value={words} onChange={(e) => setWords(e.target.value)} placeholder="Blank: the song's lyrics. Or just the lines for this part, e.g. [Outro] …"
          style={{ lineHeight: 1.5, resize: "vertical" }} /></label>
      <span className="faint small">{span !== null && !Number.isNaN(span) ? `${Math.round(span)} s part` : "Times like 4:48"} · about {n} min</span>
      <button className="btn btn-go" style={{ alignSelf: "flex-start" }} disabled={busy || bad}
        onClick={() => act(() => api.runTrack(d.slug, { action: "fix", take: t.name, start: start!, end, words, n }))}>Redo this part</button>
    </div>
  );
}

function TrackSetup({ d, disabled, onSaved, setErr }: { d: TrackDetail; disabled: boolean; onSaved: () => void; setErr: (e: string | null) => void }) {
  const init = () => ({ title: d.title, artist: d.own_artist, album: d.own_album, lang: d.lang, style: d.style, bpm: String(d.bpm), length: fmtTime(d.seconds),
    lyrics: d.lyrics, strength: d.guide_strength });
  const [f, setF] = useState(init);
  useEffect(() => setF(init()), [d.slug]);   // eslint-disable-line react-hooks/exhaustive-deps
  const [busy, setBusy] = useState(false);
  const set = (k: keyof ReturnType<typeof init>) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const save = async () => {
    const seconds = parseTime(f.length);
    if (!seconds || Number.isNaN(seconds)) { setErr("Length like 4:00"); return; }
    setBusy(true); setErr(null);
    try {
      await api.patchTrack(d.slug, { title: f.title, artist: f.artist, album: f.album, lang: f.lang, style: f.style, bpm: Number(f.bpm),
        seconds: Math.round(seconds), lyrics: f.lyrics, ...(d.guide ? { guide_strength: Number(f.strength) } : {}) });
      onSaved();
    } catch (e) { setErr(clean(e)); } finally { setBusy(false); }
  };
  return (
    <div className="col" style={{ gap: 14, padding: "0 16px 16px" }}>
      <label className="col" style={{ gap: 6 }}><span className="label">TITLE</span><input className="input" value={f.title} onChange={set("title")} /></label>
      <div className="row" style={{ gap: 12 }}>
        <label className="col" style={{ gap: 6, flex: "1 1 150px" }}><span className="label">ARTIST (BLANK = YOUR DEFAULT)</span><input className="input" value={f.artist} onChange={set("artist")} /></label>
        <label className="col" style={{ gap: 6, flex: "1 1 150px" }}><span className="label">ALBUM (BLANK = DEFAULT)</span><input className="input" value={f.album} onChange={set("album")} /></label>
      </div>
      <div className="row" style={{ gap: 12 }}>
        <label className="col" style={{ gap: 6, flex: "1 1 150px" }}><span className="label">SUNG IN</span>
          <select className="select" value={f.lang} onChange={set("lang")}>{Object.entries(d.langs).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label className="col" style={{ gap: 6, flex: "1 1 90px" }}><span className="label">TEMPO (BPM)</span>
          <input className="input" type="number" inputMode="numeric" min={50} max={200} value={f.bpm} onChange={set("bpm")} /></label>
        <label className="col" style={{ gap: 6, flex: "1 1 90px" }}><span className="label">LENGTH</span><input className="input" value={f.length} onChange={set("length")} /></label>
      </div>
      <label className="col" style={{ gap: 6 }}><span className="label">STYLE · SENT TO THE SINGER EXACTLY AS WRITTEN</span>
        <textarea className="textarea" rows={5} value={f.style} onChange={set("style")} style={{ lineHeight: 1.5, resize: "vertical" }} /></label>
      <span className="faint small" style={{ marginTop: -8 }}>Say the voice first ("one powerful female lead singer …"). A guide take steers the voice more than words do.</span>
      {d.guide && (
        <label className="col" style={{ gap: 6 }}><span className="label">GUIDE STRENGTH · TAKE {d.guide.replace(/\D+/g, "")} · {Number(f.strength).toFixed(2)}</span>
          <input type="range" min={0.1} max={1} step={0.05} value={f.strength} onChange={(e) => setF({ ...f, strength: Number(e.target.value) })} />
          <span className="faint small">Low (0.3): keeps its feel, new arrangement. High (0.7): close to the guide.</span></label>
      )}
      <label className="col" style={{ gap: 6 }}><span className="label">LYRICS · [VERSE] / [CHORUS] TAGS</span>
        <textarea className="textarea" rows={12} lang={f.lang} value={f.lyrics} onChange={set("lyrics")} style={{ lineHeight: 1.6, resize: "vertical" }} /></label>
      <button className="btn btn-go" style={{ alignSelf: "flex-start" }} disabled={busy || disabled} onClick={save}>Save</button>
    </div>
  );
}

function CoverSection({ d, busy, act }: { d: TrackDetail; busy: boolean; act: (f: () => Promise<unknown>) => void }) {
  const [prompt, setPrompt] = useState(d.cover_prompt);
  useEffect(() => setPrompt(d.cover_prompt), [d.cover_prompt]);
  const changed = prompt.trim() !== d.cover_prompt.trim();
  return (
    <section className="card pad col" style={{ gap: 12 }} aria-labelledby="cover">
      <h2 id="cover" className="section-title" style={{ margin: 0 }}>COVER</h2>
      <label className="col" style={{ gap: 6 }}><span className="label">THE PICTURE (NO WORDS: YOUR MUSIC APP SHOWS THE TITLE)</span>
        <textarea className="textarea" rows={3} value={prompt} onChange={(e) => setPrompt(e.target.value)} style={{ lineHeight: 1.5, resize: "vertical" }}
          placeholder="A lone figure on a mountain ridge at dawn, arms open, a golden sun rising through violet clouds" /></label>
      <div className="row" style={{ gap: 8 }}>
        {changed && <button className="btn" disabled={busy} onClick={() => act(() => api.patchTrack(d.slug, { cover_prompt: prompt }))}>Save</button>}
        <button className="btn btn-go" disabled={busy || !prompt.trim()} onClick={() => act(async () => {
          if (changed) await api.patchTrack(d.slug, { cover_prompt: prompt });
          await api.runTrack(d.slug, { action: "cover", n: 4 });
        })}>Draw 4 options · about 2 min</button>
      </div>
      {d.covers.length > 0 && (
        <div className="grid-tiles" role="radiogroup" aria-label="Cover options">
          {[...d.covers].reverse().map((c) => {
            const on = d.cover_name === c.name;
            return (
              <button key={c.name} role="radio" aria-checked={on} disabled={busy} onClick={() => act(() => api.patchTrack(d.slug, { cover: c.name }))}
                style={{ padding: 0, border: 0, background: "none", cursor: "pointer", borderRadius: 14, boxShadow: on ? "0 0 0 3px var(--go)" : undefined, position: "relative" }}>
                <img src={c.url} alt={on ? "Picked cover" : "Cover option"} style={{ display: "block", width: "100%", aspectRatio: "1", objectFit: "cover", borderRadius: 14 }} />
                {on && <span className="tag go" style={{ position: "absolute", top: 8, left: 8 }}>Picked</span>}
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}

function ExportSection({ d, busy, act }: { d: TrackDetail; busy: boolean; act: (f: () => Promise<unknown>) => void }) {
  const take = d.takes.find((t) => t.name === d.take);
  return (
    <section className="card pad col" style={{ gap: 12 }} aria-labelledby="export">
      <h2 id="export" className="section-title" style={{ margin: 0 }}>FILE FOR YOUR MUSIC APP</h2>
      {!d.take ? <span className="muted small">Pick a take first (Use this take).</span> : (
        <>
          <span className="small">Take {take?.n ?? d.take} → mastered (keeps its punch; −14 LUFS) → FLAC (lossless, so YouTube Music's own re-encode starts from full quality) with the title, artist, album, lyrics{d.cover ? " and cover" : ""} inside.
            {!d.cover && " No cover picked yet: the file will have no picture."}{!d.artist && " No artist name yet (Music → Edit)."}</span>
          {d.exported && (
            <div className="col" style={{ gap: 8, padding: 12, borderRadius: 12, background: "var(--panel-2)" }}>
              {d.export_stale && <span className="notice" role="status">This file is from an older take. Make it again for take {take?.n}.</span>}
              <audio controls src={d.exported} className="song-player" aria-label="Finished file" />
              <span className="small mono" style={{ overflowWrap: "anywhere" }}>{d.path}</span>
              <a className="btn" style={{ alignSelf: "flex-start" }} href={d.exported.split("?")[0]} download={d.exported_name ?? undefined}>Download {d.exported_name}</a>
            </div>
          )}
          <button className="btn btn-go" style={{ alignSelf: "flex-start" }} disabled={busy}
            onClick={() => act(() => api.runTrack(d.slug, { action: "export" }))}>{d.exported ? "Make the file again" : "Make the file"} · under a minute</button>
          {d.exported && (
            <div className="col" style={{ gap: 6 }}>
              <span className="label">UPLOAD TO YOUTUBE MUSIC (PRIVATE TO YOU)</span>
              <ol className="small" style={{ margin: 0, paddingLeft: 20, lineHeight: 1.7 }}>
                <li>Open <b>music.youtube.com</b> on the Mac, signed in.</li>
                <li>Profile picture → <b>Upload music</b> → pick the file above (or drag it onto the page).</li>
                <li>It shows in <b>Library → Songs → Uploads</b> after a few minutes, on your phone too.</li>
                <li>Phone: Settings → Playback → <b>Consistent volume off</b>, so the beat stays.</li>
              </ol>
              <label className="row" style={{ gap: 10, cursor: "pointer", minHeight: 44 }}>
                <input type="checkbox" checked={d.uploaded} disabled={busy} onChange={(e) => act(() => api.patchTrack(d.slug, { uploaded: e.target.checked }))} style={{ width: 20, height: 20 }} />
                <span>I uploaded it</span>
              </label>
            </div>
          )}
        </>
      )}
    </section>
  );
}
