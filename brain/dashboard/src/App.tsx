import { useEffect, useRef, useState, type CSSProperties, type FormEvent } from "react";
import { Accordion } from "@/components/arc/accordion/accordion";
import { Badge, type BadgeTone } from "@/components/arc/badge/badge";
import { Button } from "@/components/arc/button/button";
import { CopyButton } from "@/components/arc/copy-button/copy-button";
import { Input } from "@/components/arc/input/input";
import { MetricCard } from "@/components/arc/metric-card/metric-card";
import { NumberField } from "@/components/arc/number-field/number-field";
import { Progress } from "@/components/arc/progress/progress";
import { Rating } from "@/components/arc/rating/rating";
import { Select } from "@/components/arc/select/select";
import { SortableDataTable } from "@/components/arc/sortable-data-table/sortable-data-table";
import { Textarea } from "@/components/arc/textarea/textarea";
import logo from "./logo.svg";
import * as Dialog from "@radix-ui/react-dialog";
import type { CalendarEvent, History, Line, Meeting, Mood, State, Teams } from "./types";

const token = new URLSearchParams(location.search).get("token") || "";
const q = token ? "?token=" + encodeURIComponent(token) : "";

const DRIFT: Record<string, [string, BadgeTone, string]> = {
  on_topic: ["On track", "success", "var(--success)"],
  drifting: ["Drifting", "warning", "var(--warning)"],
  off_topic: ["Off topic", "danger", "var(--danger)"],
};
const SOURCE: Record<string, string> = { manual: "Started from the dashboard", setup: "Set up on the box", adhoc: "Ad-hoc, started on the box", calendar: "From the calendar" };

const clock = (s: number) => { s = Math.abs(Math.round(s)); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); };
const at = (t: number) => new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
const avg = (xs: number[]) => xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null;
const cap = (x: string) => x ? x[0].toUpperCase() + x.slice(1) : x;
const pct = (x: number) => Math.round(Math.max(0, Math.min(1, x)) * 100);

// Gemini's emotion per line: red when hostile, amber when strained, green when warm. Neutral and calm get no chip.
const EMOTION: Record<string, BadgeTone> = {
  aggressive: "danger", angry: "danger", shouting: "danger",
  tense: "warning", frustrated: "warning", sarcastic: "warning",
  positive: "success", laughing: "success", excited: "success",
  bored: "neutral", sad: "neutral",
};
const TONE_COLOR: Record<BadgeTone, string> = { success: "var(--success)", warning: "var(--warning)", danger: "var(--danger)", neutral: "var(--text-muted)", info: "var(--accent)" };
// One Gemini chunk's colour from its tension (0–1); aggression or shouting is always red.
const moodTone = (x: Mood): BadgeTone => x.aggression || x.shouting || (x.tension ?? 0) >= .67 ? "danger" : (x.tension ?? 0) >= .34 ? "warning" : "success";
// Meeting tone, 0 hostile to 1 calm (meeting.py tone()).
const toneOf = (v: number): [string, BadgeTone] => v >= .7 ? ["Calm", "success"] : v >= .4 ? ["Mixed", "warning"] : ["Hostile", "danger"];
// Same rule as the box screen (room.py): HEATED while the last chunk had aggression or shouting, for 10 min after it.
const heated = (m: Meeting | null) => {
  const x = m?.moods?.at(-1);
  return x && (x.aggression || x.shouting) && Date.now() / 1000 - x.t1 < 600 ? x : null;
};

async function api(path: string, body?: object) {
  const r = await fetch(path + q, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body || {}) });
  if (!r.ok) alert(`${path}: ${r.status} ${await r.text()}`);
  return r.ok;
}

function useBrain() {
  const [state, setState] = useState<State | null>(null);
  const [online, setOnline] = useState(false);
  useEffect(() => {
    let ws: WebSocket, timer: number, closed = false, lastMsg = Date.now();
    const connect = () => {
      ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws/ui" + q);
      ws.onopen = () => { lastMsg = Date.now(); setOnline(true); };
      ws.onmessage = e => { lastMsg = Date.now(); setState(JSON.parse(e.data)); };
      ws.onerror = () => ws.close();
      ws.onclose = () => { setOnline(false); if (!closed) timer = window.setTimeout(connect, 1500); };
    };
    connect();
    // The brain sends state every second; a silent socket is a stale one, so reconnect.
    const watchdog = window.setInterval(() => {
      if (ws?.readyState === WebSocket.OPEN && Date.now() - lastMsg > 6000) ws.close();
    }, 2000);
    return () => { closed = true; clearTimeout(timer); clearInterval(watchdog); ws?.close(); };
  }, []);
  return { state, online };
}

export default function App() {
  const { state: s, online } = useBrain();
  const m = s?.meeting ?? null;
  const live = s?.phase === "meeting";

  return (
    <main className="page">
      <header className="header">
        <div className="brand"><img className="logo" src={logo} alt="" /><h1 className="title">meebo</h1></div>
        <StatusChips s={s} online={online} />
      </header>

      <section className="kpis" aria-label="Room">
        <MetricCard label="Temperature" value={Math.round(s?.env?.temp_c ?? 0)} suffix="°C" context={s?.env?.temp_c != null ? "From the box" : "Waiting for the box"} />
        <MetricCard label="Humidity" value={Math.round(s?.env?.rh ?? 0)} suffix="%" context={s?.env?.rh != null ? "Relative humidity" : "Waiting for the box"} />
        <MetricCard label="People" value={m?.headcount ?? 0} context={m ? "In the room" : "Starts with a meeting"} />
      </section>

      {/* Left: the meeting and how it's going. Right: calendar, transcript, notes, diagnostics.
          The meeting-only cards are hidden until there is a meeting, so idle stays short. */}
      <div className="grid" data-meeting={m ? "" : undefined}>
        <div className="col">
          {!live && s?.phase !== "rating" && <StartPanel />}
          {live && m && <LivePanel m={m} />}
          {m?.ended_at && <WrapPanel m={m} canRate={s?.phase === "rating"} busy={!!s?.rating_busy} />}
          {m && <TalkPanel m={m} />}
          {m && <DriftPanel m={m} />}
          {m && <MoodPanel m={m} stt={s?.stt} demo={!!s?.demo} />}
          {m && <NotesPanel m={m} />}
        </div>
        <div className="col">
          <CalendarPanel teams={s?.teams} source={s?.calendar_source} calendar={s?.calendar || []} />
          {m && <TranscriptPanel m={m} partial={live ? s?.partial : undefined} />}
        </div>
      </div>

      <LeaguePanel history={s?.history || []} />
      <section className="panel diagnostics" aria-label="Diagnostics">
        <Accordion defaultOpen={-1} items={[{ title: "Status", content: <Diagnostics s={s} online={online} /> }, { title: "Test tools", content: <TestTools /> }]} />
      </section>
    </main>
  );
}

/** Microsoft Teams logo, drawn inline: the purple "T" tile in front of two people. */
function TeamsLogo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" role="img" aria-label="Microsoft Teams">
      <circle cx="26.2" cy="8.6" r="3.1" fill="#5059C9" />
      <path d="M21.6 12.6h7.6a1.8 1.8 0 0 1 1.8 1.8v6.2a5.2 5.2 0 0 1-5.2 5.2h-.2a5.2 5.2 0 0 1-4-1.9z" fill="#5059C9" />
      <circle cx="17.6" cy="6.6" r="4.4" fill="#7B83EB" />
      <path d="M11.4 12.6h11.4a1.8 1.8 0 0 1 1.8 1.8v7a7.2 7.2 0 0 1-14.4 0v-7a1.8 1.8 0 0 1 1.2-1.8z" fill="#7B83EB" />
      <rect x="1" y="8.6" width="16.6" height="16.6" rx="2.2" fill="#4B53BC" />
      <path d="M5.2 12.8h8.2v2.1h-3v8h-2.2v-8h-3z" fill="#fff" />
    </svg>
  );
}


const nowS = () => Date.now() / 1000;
const hm = (t: number) => new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const CAL_SOURCE: Record<string, string> = { fake: "Using the built-in demo event.", graph: "Reading Outlook through Microsoft Graph.", off: "No calendar yet, so the box shows “room free”." };

/** Calendar card: the mock "Connect Microsoft Teams" flow, then today's Teams meetings with the one the box shows. */
function CalendarPanel({ teams, source, calendar }: { teams?: Teams; source?: string; calendar: CalendarEvent[] }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const connected = !!teams?.connected;
  const events = teams?.events || [];
  const now = nowS();
  const onBox = teams?.on_box && events.some(e => e.id === teams.on_box) ? teams.on_box
    : (events.find(e => e.start - 600 <= now && now < e.end) ?? events.find(e => e.start > now))?.id;
  const disconnect = async () => { setBusy(true); try { await api("/api/calendar/teams/disconnect"); } finally { setBusy(false); } };
  return (
    <section className="panel calendar" aria-label="Calendar">
      <div className="calHead">
        <TeamsLogo />
        <div style={{ minWidth: 0, flex: 1 }}>
          <h2>Calendar</h2>
          <p className="hint calAccount" title={teams?.account ?? undefined}>{connected ? <>Connected · {teams?.account}</> : "Microsoft Teams"}</p>
        </div>
      </div>
      {!connected ? <>
        <p className="secondary calIntro">Connect Microsoft Teams and Meebo picks up the meeting booked for this room: its title and agenda on the box, its people in the room.</p>
        <div className="row">
          <Button onClick={() => setOpen(true)}>Connect Microsoft Teams</Button>
          {source && CAL_SOURCE[source] && <span className="hint">{CAL_SOURCE[source]}{source === "fake" && calendar[0] ? ` “${calendar[0].title}”` : ""}</span>}
        </div>
      </> : <>
        <p className="hint calCount">Today · {events.length} {events.length === 1 ? "meeting" : "meetings"}</p>
        <ul className="calList">
          {events.map(e => {
            const box = e.id === onBox, past = e.end <= now, live = e.start <= now && now < e.end;
            return (
              <li key={e.id} className="calEvent" data-box={box || undefined} data-past={past || undefined}>
                <time>{hm(e.start)}<span>{hm(e.end)}</span></time>
                <div style={{ minWidth: 0 }}>
                  <p className="calTitle">{e.title}</p>
                  <p className="hint">{e.organizer ?? "Organizer"} · {e.invitees.length} {e.invitees.length === 1 ? "attendee" : "attendees"}{e.join_url ? " · Teams meeting" : ""}</p>
                  {box && <div className="calTags"><Badge tone="danger" dot pill size="sm">On this box{live ? " · now" : " · next"}</Badge></div>}
                </div>
              </li>
            );
          })}
        </ul>
        <div className="calFoot">
          <span className="hint">{teams?.connected_at ? `Synced from Teams · connected ${hm(teams.connected_at)}` : "Synced from Teams"}</span>
          <button type="button" className="linkButton" disabled={busy} onClick={disconnect}>Disconnect</button>
        </div>
      </>}
      {open && <TeamsConnectDialog onOpenChange={setOpen} />}
    </section>
  );
}

/** A believable mock of Microsoft's sign-in and consent screens. Nothing leaves the brain: the last step calls /api/calendar/teams/connect. */
/** Mounted only while open, so every open starts at the sign-in step. */
// A demo connection, not a sign-in: it never asks for credentials and doesn't imitate
// Microsoft's login page (the dashboard is reachable on the internet).
const DEMO_ACCOUNT = "dusan@junction-team.onmicrosoft.com";

function TeamsConnectDialog({ onOpenChange }: { onOpenChange: (v: boolean) => void }) {
  const [step, setStep] = useState<"consent" | "connecting" | "done">("consent");
  useEffect(() => {
    if (step === "done") { const t = window.setTimeout(() => onOpenChange(false), 1100); return () => clearTimeout(t); }
  }, [step, onOpenChange]);
  const accept = async () => {
    setStep("connecting");
    await new Promise(r => setTimeout(r, 700));
    setStep(await api("/api/calendar/teams/connect", { account: DEMO_ACCOUNT }) ? "done" : "consent");
  };
  return (
    <Dialog.Root open onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="msOverlay" />
        <Dialog.Content className="msDialog" aria-describedby={undefined}>
          {step === "consent" ? (
            <div>
              <div className="msApp"><TeamsLogo size={36} /><div><b>Connect Microsoft Teams</b><br /><span className="msSmall">Demo connection · {DEMO_ACCOUNT}</span></div></div>
              <Dialog.Title className="msTitle">Meebo will read</Dialog.Title>
              <ul className="msScopes">
                <li>Today’s meetings for this room: titles and times</li>
                <li>Each meeting’s agenda and attendees</li>
                <li>Which meetings are Teams meetings</li>
              </ul>
              <p className="msText msSmall">This is a mock for the demo: no Microsoft sign-in happens and no credentials are asked for. Disconnect any time from the Calendar card.</p>
              <div className="msActions">
                <button type="button" className="msButton msSecondary" onClick={() => onOpenChange(false)}>Cancel</button>
                <button type="button" className="msButton" onClick={accept} autoFocus>Connect</button>
              </div>
            </div>
          ) : (
            <div className="msDone" role="status">
              {step === "connecting" ? <span className="msSpinner msSpinnerLarge" /> : <TeamsLogo size={48} />}
              <Dialog.Title className="msTitle">{step === "connecting" ? "Connecting to Microsoft Teams…" : "Microsoft Teams connected"}</Dialog.Title>
              <p className="msText">{step === "connecting" ? "Reading today’s calendar" : DEMO_ACCOUNT}</p>
            </div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

const sttTone = (stt: string): BadgeTone => stt.startsWith("mock") ? "warning" : stt.includes("error") || stt.includes("failed") ? "danger" : "neutral";

/** Header: only the box connection, plus a chip for anything that needs attention. The rest is under Diagnostics. */
function StatusChips({ s, online }: { s: State | null; online: boolean }) {
  if (!online || !s) return <div className="chips"><Badge tone="danger" dot pill>Brain offline</Badge></div>;
  const d = s.device, stt = String(s.stt || "idle"), speech = sttTone(stt);
  return (
    <div className="chips">
      <Badge tone={d.connected ? "success" : "danger"} dot pill>{d.connected ? "Box online" : "Box offline"}</Badge>
      {s.muted && <Badge tone="warning" pill>Muted</Badge>}
      {speech !== "neutral" && <Badge tone={speech} pill>{speech === "danger" ? "Speech error" : "Mock speech"}</Badge>}
      {s.demo && <Badge tone="warning" pill>Demo timing</Badge>}
    </div>
  );
}

/** Operator details: what the brain is running with and how loud the room is. */
function Diagnostics({ s, online }: { s: State | null; online: boolean }) {
  if (!online || !s) return <p className="empty">The brain is offline.</p>;
  const d = s.device, stt = String(s.stt || "idle"), speech = sttTone(stt);
  const rows: [string, string, string?][] = [
    ["Box", d.connected ? `${d.id ?? "Connected"} · ${d.transport ?? "unknown link"}` : "Offline", d.connected ? undefined : "var(--danger)"],
    ["Microphone", s.muted ? "Muted" : "Listening", s.muted ? "var(--warning)" : undefined],
    ["Speech", stt, speech === "neutral" ? undefined : TONE_COLOR[speech]],
    ["LLM", s.llm || "Heuristic (no LLM)", s.llm ? undefined : "var(--warning)"],
    ["Voice", s.tts ? "On" : "Off", s.tts ? undefined : "var(--warning)"],
    ["Timing", s.demo ? "Demo (faster)" : "Normal"],
  ];
  return (
    <div className="diag">
      <dl>{rows.map(([k, v, c]) => <div key={k}><dt>{k}</dt><dd style={{ color: c }}>{v}</dd></div>)}</dl>
      <Progress value={Math.min(100, (s.level?.rms || 0) / 60)} label="Microphone level" showValue />
    </div>
  );
}

function StartPanel() {
  const [title, setTitle] = useState("Weekly sync");
  const [agenda, setAgenda] = useState("1. Launch checklist\n2. Budget for Q1");
  const [minutes, setMinutes] = useState(30);
  const [invitees, setInvitees] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    api("/api/meeting/start", { title, agenda, minutes, invitees: invitees.split(",").map(x => x.trim()).filter(Boolean) });
  };
  return (
    <section className="panel">
      <h2>Start a meeting</h2>
      <form className="form" onSubmit={submit}>
        <Input label="Title" required value={title} onChange={e => setTitle(e.target.value)} />
        <Textarea label="Agenda" description="One item per line" value={agenda} onChange={e => setAgenda(e.target.value)} />
        <div className="split">
          <NumberField label="Minutes" value={minutes} onValueChange={setMinutes} min={1} max={240} step={5} />
          <Input label="Invitees" description="Comma separated" placeholder="Dušan, Tomas" value={invitees} onChange={e => setInvitees(e.target.value)} />
        </div>
        <div className="row"><Button type="submit">Start meeting</Button><span className="hint">or long-press the knob on the box</span></div>
      </form>
    </section>
  );
}

function LivePanel({ m }: { m: Meeting }) {
  const last = m.drift.at(-1)?.status ?? "on_topic";
  let [label, tone] = DRIFT[last];
  if (m.remaining_s < 0) [label, tone] = ["Over time", "danger"];
  if (m.paused) [label, tone] = ["Paused", "warning"];
  const left = Math.max(0, Math.min(1, m.remaining_s / (m.minutes * 60)));
  const hot = heated(m);
  return (
    <section className="panel lead" aria-label="Meeting">
      <span className="hint">{SOURCE[m.source] ?? ""}{m.source === "setup" ? ` · ${m.people} people` : ""}</span>
      <p className="meetingTitle">{m.title}</p>
      <div className="chips meetingStatus">
        <Badge tone={tone} dot pill size="lg">{label}{m.focus != null && !m.paused && m.remaining_s >= 0 ? ` · ${m.focus}` : ""}</Badge>
        {hot && <Badge tone="danger" dot pill size="lg">Heated</Badge>}
      </div>
      {hot && <p className="heated" role="status">
        {hot.aggression && hot.shouting ? "Aggression and shouting" : hot.shouting ? "Shouting" : "Aggression"} in the last chunk ({at(hot.t0)}–{at(hot.t1)}).{hot.summary ? ` ${hot.summary}` : ""}
      </p>}
      <div className="figure">
        <span className="clock">{m.remaining_s < 0 ? "+" : ""}{clock(m.remaining_s)}</span>
        <span className="hint">{m.remaining_s < 0 ? "over time" : `left of ${Math.round(m.minutes)} min`}</span>
      </div>
      <Progress className="bare" value={left * 100} label="Time left" />
      <div className="actions">
        <Button variant="secondary" onClick={() => api("/api/action")}>Action item</Button>
        <Button variant="secondary" onClick={() => api("/api/park")}>Park it</Button>
        <Button className="end" onClick={() => api("/api/meeting/end")}>End meeting</Button>
      </div>
    </section>
  );
}

function WrapPanel({ m, canRate, busy }: { m: Meeting; canRate: boolean; busy: boolean }) {
  const [rated, setRated] = useState(false);
  useEffect(() => setRated(false), [m.id, m.ratings.length]);
  const rater = m.rating_people?.[m.ratings.length];
  const w = m.wrap, rating = avg(m.ratings);
  const email = w?.email ? [w.email.subject && `Subject: ${w.email.subject}`, w.email.body].filter(Boolean).join("\n\n") : "";
  // wrap.tone is the LLM's word for the meeting (collaborative, focused, tense, heated, flat).
  const wrapTone = w?.tone ? ({ heated: "var(--danger)", tense: "var(--warning)" } as Record<string, string>)[w.tone] : undefined;
  return (
    <section className="panel lead" aria-label="Wrap-up">
      <span className="hint">Meeting wrapped · {m.title}</span>
      <p className="verdict" style={{ color: w?.should_have_been_email ? "var(--warning)" : undefined }}>
        {!w ? "Thinking about it…" : w.should_have_been_email === true ? "Should’ve been an email." : w.should_have_been_email === false ? "Worth the meeting." : "Wrapped."}
      </p>
      {w?.email_reason && <p className="secondary prose">{w.email_reason}</p>}
      {w?.summary && <p className="prose">{w.summary}</p>}
      <div className="stats">
        <div><b>{m.score ?? "–"}</b><span>Score of 100</span></div>
        <div><b>{rating != null ? rating.toFixed(1) : "–"}</b><span>Rating{m.ratings.length ? ` (${m.ratings.length})` : ""}</span></div>
        <div><b style={{ color: wrapTone }}>{w?.tone ? cap(w.tone) : "–"}</b><span>Tone</span></div>
        {m.tone != null && <div><b style={{ color: TONE_COLOR[toneOf(m.tone)[1]] }}>{pct(m.tone)}</b><span>Voice tone of 100</span></div>}
      </div>
      {canRate && <div className="sub"><Rating key={`${m.id}:${m.ratings.length}`} label={rater ? `${rater}, score` : "Preparing scores…"}
        description={busy || rated ? "Please wait for the next prompt." : "Choose a score from 1 to 5."}
        disabled={busy || rated || !rater} allowClear={false}
        onChange={async v => {
          setRated(true);
          try {
            if (!await api("/api/rate", { value: v, meeting_id: m.id, turn: m.ratings.length })) setRated(false);
          } catch { setRated(false); }
        }} /></div>}
      {!!m.named_ratings?.length && <p className="hint sub">{m.named_ratings.map(x => `${x.name}: ${x.score}/5`).join(" · ")}</p>}
      {w?.decisions?.length ? <div className="sub"><h2>Decisions</h2><ul className="list">{w.decisions.map(d => <li key={d}><span>{d}</span></li>)}</ul></div> : null}
      {w?.should_have_been_email && email && <div className="sub">
        <div className="subHead"><h2>The email this could have been</h2><CopyButton value={email} label="Copy email" /></div>
        <div className="email">{email}</div>
      </div>}
    </section>
  );
}

function TalkPanel({ m }: { m: Meeting }) {
  const share = Object.entries(m.talk_share || {});
  const expected = Math.max(m.invitees.length, m.headcount);
  const silent = expected - share.length;
  return (
    <section className="panel">
      <h2>Talk time</h2>
      {share.length ? share.map(([name, v]) => (
        <div className="talk" key={name}>
          <span className="name" title={name}>{name}</span>
          <div className="track"><i style={{ width: `${(v * 100).toFixed(1)}%` }} data-tone={v > .6 && share.length > 1 ? "warning" : undefined} /></div>
          <span className="num">{Math.round(v * 100)}%</span>
        </div>
      )) : <p className="empty">Nobody has spoken yet.</p>}
      {silent > 0 && share.length > 0 && <p className="hint foot">{silent} of {expected} people haven’t said anything.</p>}
      {!!m.speakers?.length && !m.ended_at && <details className="foot">
        <summary>Name the speakers</summary>
        <p className="hint">Say "My name is…" using a name on the attendee list, or assign a name here.</p>
        {m.speakers.map(s => <SpeakerName key={`${m.id}:${s.id}:${s.assigned_name}`} meeting={m} speaker={s} />)}
      </details>}
    </section>
  );
}

function SpeakerName({ meeting, speaker }: { meeting: Meeting; speaker: NonNullable<Meeting["speakers"]>[number] }) {
  const [name, setName] = useState(speaker.assigned_name);
  const [saving, setSaving] = useState(false);
  const sample = meeting.transcript.find(x => x.speaker_id === speaker.id)?.text;
  const save = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api("/api/meeting/speaker", { meeting_id: meeting.id, speaker_id: speaker.id, name });
    } finally { setSaving(false); }
  };
  return <form onSubmit={save} className="speaker">
    {sample && <p className="hint">{speaker.name}: “{sample}”</p>}
    <div className="inline">
      <Input label={`Name for ${speaker.name}`} value={name} maxLength={80} placeholder="Person’s name" onChange={e => setName(e.target.value)} />
      <Button variant="secondary" type="submit" disabled={saving || name === speaker.assigned_name}>{saving ? "Saving…" : "Save"}</Button>
    </div>
  </form>;
}

// The live on-topic score (room.py _topic_check: Jev's probability, smoothed) while the meeting runs,
// then the meeting's time-weighted average.
function DriftPanel({ m }: { m: Meeting }) {
  const last = m.drift.at(-1);
  const live = !m.ended_at && m.focus != null;
  const share = m.on_topic_share;
  const value = live ? m.focus! : share != null ? pct(share) : null;
  const color = DRIFT[last?.status ?? "on_topic"][2];
  return (
    <section className="panel">
      <h2>On topic</h2>
      {value != null && <>
        <div className="figure">
          <span className="clock" style={{ color }}>{value}</span>
          <span className="hint">{live ? `live, of 100${share != null ? ` · ${pct(share)} so far` : ""}` : "of 100, over the meeting"}</span>
        </div>
        {/* The bar takes the status colour (via --accent) so it matches the number above it. */}
        <Progress className="bare" value={value} label="On-topic score" style={{ "--accent": color } as CSSProperties} />
      </>}
      {m.drift.length ? <div className="timeline" aria-label="On-topic timeline">{m.drift.map(x => <span key={x.t} title={`${at(x.t)} · ${DRIFT[x.status][0]}${x.score != null ? ` ${x.score}` : ""}${x.reason ? ` · ${x.reason}` : ""}`} style={{ background: DRIFT[x.status][2] }} />)}</div> : null}
      {last ? <p className="secondary foot"><span style={{ color: "var(--foreground)" }}>{last.topic || DRIFT[last.status][0]}</span>{last.reason ? ` · ${last.reason}` : ""}</p>
        : <p className="empty">Scored live, a second or two after people speak.</p>}
    </section>
  );
}

function TranscriptPanel({ m, partial }: { m: Meeting; partial?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const lines = m.transcript || [];
  // Open on the newest lines; after that, follow new lines only while the reader is near the bottom.
  useEffect(() => { const el = ref.current; if (el) el.scrollTop = el.scrollHeight; }, []);
  useEffect(() => {
    const el = ref.current;
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 80) el.scrollTop = el.scrollHeight;
  }, [lines.length, partial]);
  return (
    <section className="panel transcriptPanel">
      <h2>{m.ended_at ? "Transcript" : "Live transcript"}</h2>
      <div className="transcript" ref={ref}>
        {/* Speaker in a fixed column (the same width as talk time's names), the line beside it. */}
        {lines.map((x, i) => <p key={i}><span className="who" title={x.speaker}>{x.speaker}</span><span><Emotion x={x} />{x.text}</span></p>)}
        {partial && <p className="partial"><span className="who" /><span>{partial}</span></p>}
        {!lines.length && !partial && <p className="empty">Listening…</p>}
      </div>
    </section>
  );
}

/** Gemini's emotion for one transcript line, intensity in the same chip. Nothing for neutral, calm or live lines. */
function Emotion({ x }: { x: Line }) {
  const e = x.emotion || "";
  if (!e || e === "neutral" || e === "calm") return null;
  const n = x.intensity;
  return (
    <span className="emo" title={`Gemini heard: ${e}${n != null ? `, intensity ${pct(n)}%` : ""}`}>
      <Badge tone={EMOTION[e] ?? "neutral"} size="sm" pill>{cap(e)}{n ? ` ${pct(n)}%` : ""}</Badge>
    </span>
  );
}

/** Gemini's mood per chunk: a block per chunk coloured by tension, the picked one's detail below, and the meeting's tone. */
function MoodPanel({ m, stt, demo }: { m: Meeting; stt?: string; demo: boolean }) {
  const moods = m.moods || [];
  const [pick, setPick] = useState<number | null>(null);
  const i = pick != null && pick < moods.length ? pick : moods.length - 1;
  const x = moods[i];
  const status = String(stt || "");
  const gemini = status.split(" | ").find(p => p.startsWith("gemini"));
  const every = demo ? "every minute (demo timing)" : "every 10 min";
  const tone = m.tone != null ? toneOf(m.tone) : null;
  const failed = status.includes("failed") || status.includes("error");
  return (
    <section className="panel">
      <div className="panelHead">
        <h2>Mood</h2>
        {m.tone != null && tone && <Badge tone={tone[1]} pill title="Average over Gemini’s chunks: 0 hostile, 100 calm">Tone {pct(m.tone)}/100 · {tone[0]}</Badge>}
      </div>
      {!x ? <p className="empty">{gemini ? `Gemini reads the room’s voices ${every}. The first mood shows up after the first chunk.`
            : "Gemini isn’t transcribing this meeting, so there’s no mood reading."}</p>
        : <>
          <div className="timeline moods" role="group" aria-label="Mood per Gemini chunk">
            {moods.map((y, j) => {
              const label = `${at(y.t0)}–${at(y.t1)} · ${cap(y.overall || "unknown")} · tension ${pct(y.tension ?? 0)}%${y.aggression ? " · aggression" : ""}${y.shouting ? " · shouting" : ""}${y.summary ? ` · ${y.summary}` : ""}`;
              return <button key={y.t0} type="button" aria-pressed={j === i} aria-label={label} title={label}
                style={{ background: TONE_COLOR[moodTone(y)] }} onClick={() => setPick(j === moods.length - 1 ? null : j)}>
                {y.aggression || y.shouting ? "!" : ""}
              </button>;
            })}
          </div>
          <div className="moodMeta">
            <span className="hint">{at(x.t0)}–{at(x.t1)}{i < moods.length - 1 ? "" : " · latest"}</span>
            {x.overall && <Badge tone={EMOTION[x.overall] ?? "neutral"} size="sm" pill>{cap(x.overall)}</Badge>}
            <Badge tone={moodTone(x)} size="sm" pill>Tension {pct(x.tension ?? 0)}%</Badge>
            {(x.aggression || x.shouting) && <Badge tone="danger" size="sm" pill>{x.aggression && x.shouting ? "Aggression, shouting" : x.aggression ? "Aggression" : "Shouting"}</Badge>}
          </div>
          {x.summary && <p className="foot">{x.summary}</p>}
        </>}
      {/* The full speech status lives under Diagnostics; here only when it explains a missing reading. */}
      {failed && <p className="hint foot" style={{ color: "var(--danger)" }}>Speech: {status}</p>}
    </section>
  );
}

type Item = { text: string; meta: string };

/** Action items, parking lot and Meebo's nudges in one card, with one hint for the knob instead of three. */
function NotesPanel({ m }: { m: Meeting }) {
  const groups: [string, Item[]][] = [
    ["Action items", [...m.actions.map(a => ({ text: a.text, meta: at(a.t) })),
      ...(m.wrap?.action_items || []).filter(a => !m.actions.some(x => x.text === a)).map(a => ({ text: a, meta: "From transcript" }))]],
    ["Parking lot", m.parked.map(p => ({ text: p.text, meta: at(p.t) }))],
    ["What Meebo said", m.nudges.map(n => ({ text: `“${n.text}”`, meta: at(n.t) + (n.spoken ? "" : " · not spoken") }))],
  ];
  const any = groups.some(([, items]) => items.length);
  return (
    <section className="panel notes" aria-label="Notes">
      {!any && <><h2>Action items</h2><p className="empty">No action items, parked topics or nudges yet.</p></>}
      {any && groups.map(([title, items]) => (
        <div key={title} className="noteGroup">
          <h2>{title}</h2>
          {items.length ? <ul className="list">{items.map((x, i) => <li key={i}><span>{x.text}</span><time>{x.meta}</time></li>)}</ul>
            : <p className="empty">None yet.</p>}
        </div>
      ))}
      {!m.ended_at && <p className="hint foot">On the box: tap the knob to save the last 30 seconds as an action item, double-tap to park a tangent.</p>}
    </section>
  );
}

function LeaguePanel({ history }: { history: History[] }) {
  const rows = history.map(h => ({
    id: h.id ?? String(h.started_at), title: h.title, email: !!h.email,
    when: new Date(h.started_at * 1000).toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" }),
    minutes: `${h.minutes_actual}/${Math.round(h.minutes_planned)}`,
    rating: avg(h.ratings) ?? -1, score: h.score ?? -1,
  }));
  return (
    <section className="panel league">
      <h2>League table</h2>
      <div className="tableScroll">
        <SortableDataTable rows={rows} rowKey="id" caption="League table" emptyMessage="No meetings yet." itemName={{ one: "meeting", other: "meetings" }}
          defaultSort={{ key: "score", direction: "desc" }}
          columns={[
            { key: "title", label: "Meeting", render: (_, r) => <span>{r.title} {r.email && <Badge tone="warning" size="sm" pill>Email</Badge>}<span className="hint leagueWhen">{r.when}</span></span> },
            { key: "minutes", label: "Min", numeric: true },
            { key: "rating", label: "Rating", numeric: true, sortable: true, render: v => (v as number) < 0 ? "–" : (v as number).toFixed(1) },
            { key: "score", label: "Score", numeric: true, sortable: true, render: v => (v as number) < 0 ? "–" : String(v) },
          ]} />
      </div>
    </section>
  );
}

function TestTools() {
  const [say, setSay] = useState("We've drifted from the agenda. Back to the budget?");
  const [line, setLine] = useState("Did anyone watch the football last night?");
  const [speaker, setSpeaker] = useState("speaker_0");
  return (
    <div className="tools">
      <div className="row" style={{ alignItems: "flex-end" }}>
        <div style={{ flex: 1, minWidth: 200 }}><Input label="Make the box say" value={say} onChange={e => setSay(e.target.value)} /></div>
        <Button variant="secondary" onClick={() => api("/api/say", { text: say })}>Say it</Button>
      </div>
      <div className="row" style={{ alignItems: "flex-end" }}>
        <div style={{ width: 160 }}><Select label="Speaker" value={speaker} onValueChange={setSpeaker}
          options={[{ value: "speaker_0", label: "Speaker 1" }, { value: "speaker_1", label: "Speaker 2" }, { value: "speaker_2", label: "Speaker 3" }]} /></div>
        <div style={{ flex: 1, minWidth: 200 }}><Input label="Inject a transcript line" value={line} onChange={e => setLine(e.target.value)} /></div>
        <Button variant="secondary" onClick={() => api("/api/inject", { text: line, speaker })}>Add line</Button>
      </div>
    </div>
  );
}
