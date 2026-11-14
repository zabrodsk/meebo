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
import type { CalendarEvent, History, Line, Meeting, Mood, Overview, ScoreParts, SpeakerStat, State, Teams } from "./types";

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
// Current audio only. Long transcript chunks are historical summaries.
const heated = (m: Meeting | null) => {
  const x = m?.live_mood;
  return x?.heated && Date.now() / 1000 < x.expires_at ? x : null;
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

// Manager: what a meeting was worth and who brought it, for the people who run meetings.
// Internal: our live and debug view of the box. The tab lives in the URL hash, so #internal can be bookmarked.
type Tab = "manager" | "internal";
const TABS: [Tab, string][] = [["manager", "Manager"], ["internal", "Internal"]];
const hashTab = (): Tab => location.hash === "#internal" ? "internal" : "manager";

function useTab() {
  const [tab, setTab] = useState<Tab>(hashTab);
  useEffect(() => {
    const on = () => setTab(hashTab());
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  return [tab, (t: Tab) => { history.replaceState(null, "", t === "manager" ? location.pathname + location.search : "#internal"); setTab(t); }] as const;
}

export default function App() {
  const { state: s, online } = useBrain();
  const [tab, setTab] = useTab();
  return (
    <main className="page">
      <header className="header">
        <div className="brand"><img className="logo" src={logo} alt="" /><h1 className="title">meebo</h1></div>
        <nav className="tabs" role="tablist" aria-label="View">
          {TABS.map(([id, label]) => <button key={id} type="button" role="tab" id={`tab-${id}`} aria-selected={tab === id}
            aria-controls="view" onClick={() => setTab(id)}>{label}</button>)}
        </nav>
        <StatusChips s={s} online={online} />
      </header>
      <div id="view" role="tabpanel" aria-labelledby={`tab-${tab}`} className="view">
        {tab === "manager" ? <ManagerView s={s} /> : <InternalView s={s} online={online} />}
      </div>
    </main>
  );
}

function InternalView({ s, online }: { s: State | null; online: boolean }) {
  const m = s?.meeting ?? null;
  const live = s?.phase === "meeting";
  return (
    <>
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

      <section className="panel diagnostics" aria-label="Diagnostics">
        <Accordion defaultOpen={-1} items={[{ title: "Status", content: <Diagnostics s={s} online={online} /> }, { title: "Test tools", content: <TestTools /> }]} />
      </section>
    </>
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
        <Badge tone={tone} dot pill size="lg">{label}</Badge>
        {hot && <Badge tone="danger" dot pill size="lg">Heated</Badge>}
        {m.score != null && <Badge tone={scoreTone(m.score)} pill size="lg">Meeting score {m.score}%</Badge>}
      </div>
      {hot && <p className="heated" role="status">
        {hot.summary || "The recent conversation sounds heated."}
      </p>}
      <div className="figure">
        <span className="clock">{m.remaining_s < 0 ? "+" : ""}{clock(m.remaining_s)}</span>
        <span className="hint">{m.remaining_s < 0 ? "over time" : `left of ${Math.round(m.minutes)} min`}</span>
      </div>
      <Progress className="bare" value={left * 100} label="Time left" />
      <div className="actions">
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
  const current = m.live_mood && Date.now() / 1000 < m.live_mood.expires_at ? m.live_mood : null;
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
      {!m.ended_at && <div className="moodMeta" role="status">
        <Badge tone={current?.heated ? "danger" : current ? "success" : "neutral"} pill>
          {current ? cap(current.overall || "unknown") : "Waiting for fresh audio"}
        </Badge>
        <span className="hint">Recent voices · updates about every 2 seconds</span>
      </div>}
      {current?.summary && <p className="foot">{current.summary}</p>}
      {!x ? <p className="hint">{gemini ? `Longer audio summaries arrive ${every}.`
            : "No historical audio summary yet."}</p>
        : <>
          <p className="hint">Earlier audio summaries</p>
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
    ["What Meebo said", m.nudges.map(n => ({ text: `“${n.text}”`, meta: at(n.t) + (n.spoken ? "" : " · not spoken") }))],
    ["Parking lot", m.parked.map(p => ({ text: p.text, meta: at(p.t) }))],
    ["Action items", [...m.actions.map(a => ({ text: a.text, meta: at(a.t) })),
      ...(m.wrap?.action_items || []).filter(a => !m.actions.some(x => x.text === a)).map(a => ({ text: a, meta: "From transcript" }))]],
  ];
  const any = groups.some(([, items]) => items.length);
  return (
    <section className="panel notes" aria-label="Notes">
      {!any && <><h2>What Meebo said</h2><p className="empty">No nudges, parked topics or action items yet.</p></>}
      {any && groups.map(([title, items]) => (
        <div key={title} className="noteGroup">
          <h2>{title}</h2>
          {items.length ? <ul className="list">{items.map((x, i) => <li key={i}><span>{x.text}</span><time>{x.meta}</time></li>)}</ul>
            : <p className="empty">None yet.</p>}
        </div>
      ))}
      {!m.ended_at && <p className="hint foot">On the box: double-tap the knob to park a tangent.</p>}
    </section>
  );
}

/** One meeting as the manager tab reads it: the one in progress or just ended, or one from the archive. */
type Report = {
  id: string; title: string; live: boolean; started_at: number; minutes: number; planned: number; people: number;
  score?: number | null; on_topic?: number | null; tone?: number | null; summary?: string | null; email?: boolean | null;
  stats: SpeakerStat[]; organizer: string; parts: ScoreParts;
};

const fromMeeting = (m: Meeting): Report => ({
  id: m.id, title: m.title, live: !m.ended_at, started_at: m.started_at, minutes: m.elapsed_s / 60, planned: m.minutes,
  people: m.headcount, score: m.score, on_topic: m.on_topic_share, tone: m.tone, summary: m.wrap?.summary,
  email: m.wrap?.should_have_been_email, stats: m.speaker_stats || [], organizer: m.organizer || "", parts: m.score_parts || {},
});
const fromHistory = (h: History): Report => ({
  id: h.id ?? String(h.started_at), title: h.title, live: false, started_at: h.started_at, minutes: h.minutes_actual,
  planned: h.minutes_planned, people: h.headcount ?? h.speaker_stats?.length ?? 0, score: h.score, on_topic: h.on_topic_share,
  tone: h.tone, summary: h.summary, email: h.email, stats: h.speaker_stats || [], organizer: h.organizer || "", parts: h.score_parts || {},
});

// The meeting score (meeting.py SCORE_PARTS): label, weight, and what the organizer can do about it live.
const PARTS: [keyof ScoreParts, string, number, string][] = [
  ["on_topic", "On the agenda", 40, "Steer back to the agenda"],
  ["balance", "Everyone heard", 20, "Bring the quiet ones in"],
  ["tone", "Tone", 15, "Calm the room down"],
  ["on_time", "On time", 15, "Wrap up, you’re over time"],
  ["room", "Room", 10, "Open a window or cool the room"],
];
// Green from 80, amber from 70 (insights count under 70 as a bad meeting), red below.
const scoreTone = (v: number): BadgeTone => v >= 80 ? "success" : v >= 70 ? "warning" : "danger";
const firstName = (name: string) => name.split(" ")[0];

const day = (t: number) => new Date(t * 1000).toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" });
// A person's rating, 0–100: green from 70, amber from 45, red below (the same bands as the box's on-topic score).
const ratingTone = (r: number): BadgeTone => r >= 70 ? "success" : r >= 45 ? "warning" : "danger";
const TAG: Record<string, BadgeTone> = { "Most value": "success", "On track": "success", Steady: "neutral", Quiet: "neutral", Dominated: "warning", "Drifted off": "warning", Heated: "danger" };
// A person's tone from Gemini's per-line emotion (meeting.py EMOTION_TONE), as a word.
const personTone = (v: number | null) => v == null ? "–" : v >= .75 ? "Positive" : v >= .55 ? "Neutral" : v >= .35 ? "Tense" : "Hostile";

type View = { kind: "overview" } | { kind: "meeting"; id: string } | { kind: "person"; key: string };
const PERIODS: [number, string][] = [[7, "This week"], [28, "4 weeks"], [91, "Quarter"]];
const PERIOD_WORD: Record<number, string> = { 7: "week", 28: "4 weeks", 91: "quarter" };
const date = (t: number) => new Date(t * 1000).toLocaleDateString([], { day: "numeric", month: "short" });
const eur = (v: number) => "€" + Math.round(v).toLocaleString("en").replace(/,/g, " ");

/** The manager tab, in the order a manager asks: are meetings getting better, what to fix first,
    who to coach, who is losing time. A meeting or a person opens in place, with a way back. */
function ManagerView({ s }: { s: State | null }) {
  const [view, setView] = useState<View>({ kind: "overview" });
  const [days, setDays] = useState(28);
  const history = s?.history || [];
  const data = useOverview(days, history.length);
  const live = s?.meeting && !s.meeting.ended_at ? s.meeting : null;
  const open = (v: View) => { setView(v); scrollTo({ top: 0 }); };
  const back = <button type="button" className="linkButton backLink" onClick={() => open({ kind: "overview" })}>← Overview</button>;
  if (view.kind === "meeting") return <>{back}<MeetingView id={view.id} s={s} /></>;
  if (view.kind === "person" && data) return <>{back}<PersonView data={data} person={view.key} open={open} /></>;
  return (
    <>
      {live && <LiveBanner m={live} onOpen={() => open({ kind: "meeting", id: live.id })} />}
      <div className="periodBar">
        <h2 className="overviewTitle">Meetings overview</h2>
        <div className="tabs" role="radiogroup" aria-label="Period">
          {PERIODS.map(([d, label]) => <button key={d} type="button" role="radio" aria-checked={days === d} aria-selected={days === d} onClick={() => setDays(d)}>{label}</button>)}
        </div>
      </div>
      {!data ? <section className="panel"><p className="empty">Loading the overview…</p></section> : !data.kpis.meetings
        ? <section className="panel"><p className="empty">No meetings in this period yet.</p></section> : <>
          <Kpis data={data} />
          <TrendPanel data={data} />
          <FixFirst data={data} open={open} />
          <div className="grid twoCards">
            <CoachPanel data={data} open={open} />
            <LosingPanel data={data} open={open} />
          </div>
          <PeopleTable data={data} open={open} />
          <RecentPanel data={data} open={open} />
        </>}
    </>
  );
}

function useOverview(days: number, meetings: number) {
  const [data, setData] = useState<Overview | null>(null);
  useEffect(() => {
    let live = true;
    const load = () => fetch(`/api/insights?days=${days}${token ? "&token=" + encodeURIComponent(token) : ""}`)
      .then(r => r.ok ? r.json() : null).then(d => { if (live && d) setData(d); }).catch(() => {});
    load();
    const t = window.setInterval(load, 30000);
    return () => { live = false; clearInterval(t); };
  }, [days, meetings]);
  return data?.days === days ? data : null;
}

/** The meeting running right now: its live score and what would lift it, one click from its report. */
function LiveBanner({ m, onOpen }: { m: Meeting; onOpen: () => void }) {
  return (
    <section className="panel liveBanner" aria-label="Live meeting">
      <Badge tone="danger" dot pill>Live now</Badge>
      <div className="liveWhat">
        <b>{m.title}</b>
        <span className="hint">{m.organizer ? `Organized by ${firstName(m.organizer)} · ` : ""}{Math.round(m.elapsed_s / 60)} of {Math.round(m.minutes)} min · {m.headcount} people</span>
      </div>
      {m.score != null && <span className="liveScore" style={{ color: TONE_COLOR[scoreTone(m.score)] }}>{m.score}</span>}
      <Button variant="secondary" onClick={onOpen}>Open live report</Button>
    </section>
  );
}

/** Four numbers: the team's score, the time meetings take, the time bad ones waste, and how many ran over. */
function Kpis({ data }: { data: Overview }) {
  const k = data.kpis, p = data.prev, word = PERIOD_WORD[data.days] ?? `${data.days} days`;
  const delta = (now: number | null, then: number | null, unit = "") => now == null || then == null || !p.meetings ? `No earlier ${word} to compare`
    : now === then ? `Same as the previous ${word}` : `${now > then ? "+" : "−"}${Math.abs(now - then)}${unit} vs the previous ${word}`;
  return (
    <section className="kpis kpis4" aria-label="Key numbers">
      <MetricCard label="Meeting score" value={k.score ?? 0} suffix={"\u00a0/ 100"} context={delta(k.score, p.score)} />
      <MetricCard label="Time in meetings" value={k.hours} suffix={"\u00a0h"} context={`${k.meetings} meetings, everyone’s hours added up`} />
      <MetricCard label="Lost in bad meetings" value={k.lost_hours} suffix={"\u00a0h"} context={`≈ ${eur(k.lost_eur)} at ${eur(data.hourly_eur)}/h · ${delta(k.lost_hours, p.lost_hours, " h")}`} />
      <MetricCard label="Ran over time" value={k.over} suffix={`\u00a0of ${k.meetings}`} context={`${k.email} could’ve been an email`} />
    </section>
  );
}

/** The team's score per week, 12 weeks: one line on a 50–100 scale with the bad-meeting line at 70. */
function TrendPanel({ data }: { data: Overview }) {
  const weeks = data.weeks, lo = 50, hi = 100;
  const y = (v: number) => (hi - Math.max(lo, Math.min(hi, v))) / (hi - lo) * 100;
  const pts = weeks.map((w, i) => w.score == null ? null : [i + .5, y(w.score)] as const);
  const path = pts.reduce((d, p, i) => p ? d + `${d && pts[i - 1] ? "L" : "M"}${p[0]},${p[1]}` : d, "");
  return (
    <section className="panel" aria-label="Score per week">
      <div className="panelHead">
        <h2>Meeting score per week</h2>
        <span className="hint">Last {weeks.length} weeks · dashed line: bad below {data.bad_below}</span>
      </div>
      <div className="trend">
        <div className="trendAxis" aria-hidden="true">{[100, 85, 70, 55].map(v => <span key={v} style={{ top: `${y(v)}%` }}>{v}</span>)}</div>
        <div className="trendPlot">
          <svg viewBox={`0 0 ${weeks.length} 100`} preserveAspectRatio="none" aria-hidden="true">
            {[100, 85, 55].map(v => <line key={v} className="grid" x1="0" x2={weeks.length} y1={y(v)} y2={y(v)} />)}
            <line className="badLine" x1="0" x2={weeks.length} y1={y(data.bad_below)} y2={y(data.bad_below)} />
            <path d={path} />
          </svg>
          {weeks.map((w, i) => w.score != null && <span key={i} className="dot" style={{ left: `${(i + .5) / weeks.length * 100}%`, top: `${y(w.score)}%` }} />)}
          <div className="hits">
            {weeks.map((w, i) => (
              <button key={i} type="button" aria-label={`Week of ${date(w.start)}: ${w.score == null ? "no meetings" : `score ${w.score}, ${w.meetings} meetings, ${w.lost_hours} h lost`}`}>
                <span className="tip" data-edge={i < 2 ? "start" : i > weeks.length - 3 ? "end" : undefined}>
                  <b>Week of {date(w.start)}</b>
                  {w.score == null ? "No meetings" : <>Score {w.score} · {w.meetings} meetings<br />{w.lost_hours} h lost in bad ones</>}
                </span>
              </button>
            ))}
          </div>
        </div>
        <div className="trendWeeks" aria-hidden="true">{weeks.map((w, i) => <span key={i}>{i % 2 === weeks.length % 2 ? date(w.start) : ""}</span>)}</div>
      </div>
    </section>
  );
}

/** Recurring meetings, the ones costing the team most first, each with its weak spot and what to do about it. */
function FixFirst({ data, open }: { data: Overview; open: (v: View) => void }) {
  const rows = data.series.slice(0, 5);
  return (
    <section className="panel" aria-label="Fix these first">
      <div className="panelHead">
        <h2>Fix these first</h2>
        <span className="hint">Recurring meetings, most hours lost first</span>
      </div>
      {!rows.length ? <p className="empty">No meeting repeated in this period.</p> : <ol className="fixList">
        {rows.map(x => (
          <li key={x.title + x.organizer}>
            <button type="button" className="rowButton" onClick={() => open({ kind: "meeting", id: x.last_id })}>
              <span className="fixScore" style={{ color: TONE_COLOR[scoreTone(x.score)] }}>{x.score}</span>
              <span className="fixWhat">
                <b>{x.title}</b>
                <span className="hint">{data.names[x.organizer] ?? "No organizer"} · {x.runs} times · {x.hours} h of people’s time{x.lost_hours ? `, ${x.lost_hours === x.hours ? "all" : `${x.lost_hours} h`} of it in bad runs` : ""}</span>
                <span className="fixAdvice">{x.weakness && <Badge tone={x.score < data.bad_below ? "danger" : "warning"} size="sm" pill>{x.weakness}</Badge>}{x.advice}</span>
              </span>
            </button>
          </li>
        ))}
      </ol>}
    </section>
  );
}

/** Organizers whose meetings score worst: the people to coach, with the habit to work on. */
function CoachPanel({ data, open }: { data: Overview; open: (v: View) => void }) {
  const rows = data.people.filter(p => p.org_score != null && p.org_score < 80 && p.organized >= 2).sort((a, b) => a.org_score! - b.org_score!).slice(0, 3);
  return (
    <section className="panel" aria-label="Organizers to coach">
      <h2>Organizers to coach</h2>
      {!rows.length ? <p className="empty">Every organizer’s meetings score 80 or more.</p> : <ul className="miniList">
        {rows.map(p => (
          <li key={p.key}><button type="button" className="rowButton" onClick={() => open({ kind: "person", key: p.key })}>
            <span className="miniScore" style={{ color: TONE_COLOR[scoreTone(p.org_score!)] }}>{p.org_score}</span>
            <span><b>{p.name}</b><span className="hint">{p.organized} meetings{p.org_trend ? ` · ${p.org_trend > 0 ? "▲" : "▼"} ${Math.abs(p.org_trend)}` : ""}{p.org_weakness ? ` · ${p.org_weakness.toLowerCase()}` : ""}</span></span>
          </button></li>
        ))}
      </ul>}
      <p className="hint foot">Each meeting’s score goes to whoever sent the invite.</p>
    </section>
  );
}

/** Attendees losing the most hours in other people's bad meetings, and where. */
function LosingPanel({ data, open }: { data: Overview; open: (v: View) => void }) {
  const rows = data.people.filter(p => p.lost_hours > 0).sort((a, b) => b.lost_hours - a.lost_hours).slice(0, 3);
  return (
    <section className="panel" aria-label="Losing the most time">
      <h2>Losing the most time</h2>
      {!rows.length ? <p className="empty">Nobody sat in a bad meeting this period.</p> : <ul className="miniList">
        {rows.map(p => (
          <li key={p.key}><button type="button" className="rowButton" onClick={() => open({ kind: "person", key: p.key })}>
            <span className="miniScore">{p.lost_hours}<small> h</small></span>
            <span><b>{p.name}</b><span className="hint">mostly in {p.lost_in} · sits in {p.attended} meetings</span></span>
          </button></li>
        ))}
      </ul>}
      <p className="hint foot">Hours as an attendee in meetings scoring under {data.bad_below}.</p>
    </section>
  );
}

/** Everyone in one table: how their meetings go, how the meetings they sit in go, and what they bring when they speak. */
function PeopleTable({ data, open }: { data: Overview; open: (v: View) => void }) {
  const rows = data.people.map(p => ({ ...p, org: p.org_score ?? -1, att: p.att_score ?? -1, contrib: p.contribution ?? -1 }));
  const num = (v: unknown) => (v as number) < 0 ? "–" : String(v);
  const colored = (v: unknown) => (v as number) < 0 ? "–" : <span style={{ color: TONE_COLOR[scoreTone(v as number)] }}>{v as number}</span>;
  return (
    <section className="panel league" aria-label="People">
      <div className="panelHead"><h2>People</h2><span className="hint">Click a name for their record</span></div>
      <div className="tableScroll">
        <SortableDataTable rows={rows} rowKey="key" caption="People" emptyMessage="Nobody yet." itemName={{ one: "person", other: "people" }}
          defaultSort={{ key: "lost_hours", direction: "desc" }}
          columns={[
            { key: "name", label: "Person", render: (_, r) => <button type="button" className="personLink" onClick={() => open({ kind: "person", key: r.key })}>{r.name}<span className="hint leagueWhen">organizes {r.organized} · attends {r.attended}</span></button> },
            { key: "org", label: "Their meetings", numeric: true, sortable: true, render: colored },
            { key: "att", label: "Meetings they attend", numeric: true, sortable: true, render: colored },
            { key: "lost_hours", label: "Hours lost", numeric: true, sortable: true },
            { key: "contrib", label: "Contribution", numeric: true, sortable: true, render: num },
          ]} />
      </div>
    </section>
  );
}

function RecentPanel({ data, open }: { data: Overview; open: (v: View) => void }) {
  const rows = data.meetings.slice(-8).reverse();
  return (
    <section className="panel" aria-label="Recent meetings">
      <h2>Recent meetings</h2>
      <ul className="list">
        {rows.map(x => <li key={x.id}>
          <button type="button" className="rowButton between" onClick={() => open({ kind: "meeting", id: x.id })}>
            <span>{x.title} <span className="hint">· {data.names[x.organizer] ?? "–"} · {day(x.started_at)}{x.minutes > x.planned ? ` · ${Math.round(x.minutes - x.planned)} min over` : ""}</span></span>
            <Badge tone={scoreTone(x.score)} size="sm" pill>{x.score}</Badge>
          </button>
        </li>)}
      </ul>
    </section>
  );
}

/** One person: the meetings they run, the ones they sit in, what they bring, and their latest meetings. */
function PersonView({ data, person, open }: { data: Overview; person: string; open: (v: View) => void }) {
  const p = data.people.find(x => x.key === person);
  if (!p) return <section className="panel"><p className="empty">No meetings for this person in the period.</p></section>;
  const theirs = data.meetings.filter(x => x.organizer === person || x.attendees.includes(person)).slice(-10).reverse();
  const big = (v: number | null) => <b style={{ color: v != null ? TONE_COLOR[scoreTone(v)] : undefined }}>{v ?? "–"}</b>;
  return (
    <section className="panel lead" aria-label={p.name}>
      <span className="hint">Last {PERIOD_WORD[data.days] ?? `${data.days} days`}</span>
      <p className="meetingTitle">{p.name}</p>
      <div className="roles roles3">
        <div className="roleBox">
          <span className="hint">Meetings they organize</span>
          {p.organized ? <>{big(p.org_score)}
            <span className="secondary">{p.organized} meetings{p.org_trend ? ` · ${p.org_trend > 0 ? "▲" : "▼"} ${Math.abs(p.org_trend)} vs before` : ""}{p.org_over_min ? ` · ${p.org_over_min} min over` : ""}{p.org_email ? ` · ${p.org_email} could’ve been emails` : ""}</span>
            {p.org_weakness && <span><Badge tone="warning" size="sm" pill>{p.org_weakness}</Badge></span>}</>
            : <span className="empty">Organized none.</span>}
        </div>
        <div className="roleBox">
          <span className="hint">Meetings they attend</span>
          {p.attended ? <>{big(p.att_score)}
            <span className="secondary">{p.attended} meetings · {p.lost_hours} h in bad ones{p.lost_in ? `, mostly ${p.lost_in}` : ""}</span></>
            : <span className="empty">Attended none.</span>}
        </div>
        <div className="roleBox">
          <span className="hint">Contribution when they speak</span>
          {big(p.contribution)}
          <span className="secondary">On the agenda, fair airtime and tone, from what they said</span>
        </div>
      </div>
      <ul className="list personMeetings">
        {theirs.map(x => <li key={x.id}>
          <button type="button" className="rowButton between" onClick={() => open({ kind: "meeting", id: x.id })}>
            <span>{x.title} <span className="hint">· {x.organizer === person ? "organized" : `by ${data.names[x.organizer] ?? "–"}`} · {day(x.started_at)}</span></span>
            <Badge tone={scoreTone(x.score)} size="sm" pill>{x.score}</Badge>
          </button>
        </li>)}
      </ul>
    </section>
  );
}

/** One meeting's report: live from the brain, from the recent history, or fetched from the archive. */
function MeetingView({ id, s }: { id: string; s: State | null }) {
  const [fetched, setFetched] = useState<History | null>(null);
  const known = s?.meeting?.id === id ? fromMeeting(s.meeting) : (() => { const h = s?.history.find(x => x.id === id); return h ? fromHistory(h) : null; })();
  useEffect(() => {
    if (known) return;
    let live = true;
    fetch(`/api/meetings/${encodeURIComponent(id)}${q}`).then(r => r.ok ? r.json() : null).then(d => { if (live) setFetched(d); }).catch(() => {});
    return () => { live = false; };
  }, [id, !!known]);
  const r = known ?? (fetched ? fromHistory(fetched) : null);
  if (!r) return <section className="panel"><p className="empty">Loading the meeting…</p></section>;
  return <><ReportPanel r={r} /><PeoplePanel r={r} /></>;
}

function ReportPanel({ r }: { r: Report }) {
  const top = r.stats.length > 1 ? r.stats[0] : null;
  // Gemini's chunk moods when there are any, else the people's line tones weighted by talk.
  const voiced = r.stats.filter(x => x.tone != null);
  const share = voiced.reduce((a, x) => a + x.talk_share, 0);
  const lineTone = share ? voiced.reduce((a, x) => a + x.tone! * x.talk_share, 0) / share : null;
  const tone = (r.tone ?? lineTone) != null ? toneOf((r.tone ?? lineTone)!) : null;
  return (
    <section className="panel lead report" aria-label="Meeting report">
      <span className="hint">{r.live ? "In progress · updates as people speak" : "Meeting report"} · {day(r.started_at)}</span>
      <p className="meetingTitle">{r.title}</p>
      <div className="chips meetingStatus">
        {r.live && <Badge tone="danger" dot pill>Live</Badge>}
        <Badge pill>{Math.round(r.minutes)} of {Math.round(r.planned)} min</Badge>
        <Badge pill>{r.people} {r.people === 1 ? "person" : "people"}</Badge>
        {r.organizer && <Badge pill>Organized by {firstName(r.organizer)}</Badge>}
        {tone && <Badge tone={tone[1]} pill>{tone[0]}</Badge>}
        {top && <Badge tone="success" pill>Most value: {top.name}</Badge>}
        {r.email === true && <Badge tone="warning" pill>Could’ve been an email</Badge>}
      </div>
      <ScoreBreakdown score={r.score} parts={r.parts} live={r.live} />
      {r.summary && <p className="prose secondary">{r.summary}</p>}
    </section>
  );
}

/** The score and what makes it: one bar per part. While the meeting runs, the part that would lift it most
    is named, so the organizer can act on it: steer back, bring someone in, wrap up, open a window. */
function ScoreBreakdown({ score, parts, live }: { score?: number | null; parts: ScoreParts; live: boolean }) {
  const have = PARTS.filter(([k]) => parts[k] != null);
  const total = have.reduce((a, [, , w]) => a + w, 0) || 1;
  const lift = have.map(([k, label, w, hint]) => ({ label, hint, gain: Math.round((1 - parts[k]!) * w / total * 100) }))
    .sort((a, b) => b.gain - a.gain)[0];
  return (
    <div className="scoreBox">
      <div className="scoreBig">
        <b style={{ color: score != null ? TONE_COLOR[scoreTone(score)] : undefined }}>{score ?? "–"}</b>
        <span className="hint">{live ? "Live score of 100 · updates every second" : "Meeting score of 100"}</span>
        {live && lift && lift.gain >= 3 && <p className="lift"><span className="hint">Biggest lift</span>{lift.hint} <span className="hint">up to +{lift.gain}</span></p>}
      </div>
      <dl className="parts">
        {PARTS.map(([k, label, w]) => {
          const v = parts[k];
          return <div key={k} data-off={v == null || undefined}>
            <dt>{label} <span className="hint">· {w}</span></dt>
            <div className="track"><i style={{ width: `${v == null ? 0 : pct(v)}%`, background: v == null ? undefined : TONE_COLOR[scoreTone(pct(v))] }} /></div>
            <dd>{v == null ? "no data" : pct(v)}</dd>
          </div>;
        })}
      </dl>
    </div>
  );
}

/** Who brought the most value: each person ranked by rating, with the numbers behind it and one line on why. */
function PeoplePanel({ r }: { r: Report }) {
  return (
    <section className="panel" aria-label="People">
      <div className="panelHead">
        <h2>Who brought the value</h2>
        <span className="hint">Rating of 100 · on agenda 50 · fair airtime 30 · tone 20</span>
      </div>
      {!r.stats.length ? <p className="empty">Nobody has spoken yet.</p> : <ol className="people">
        {r.stats.map((x, i) => (
          <li key={x.name} data-top={i === 0 && r.stats.length > 1 ? "" : undefined}>
            <span className="rank">{i + 1}</span>
            <div className="person">
              <div className="personHead">
                <span className="personName" title={x.name}>{x.name}</span>
                <Badge tone={TAG[x.tag] ?? "neutral"} size="sm" pill>{x.tag}</Badge>
              </div>
              <p className="why">{x.why}</p>
              <dl className="personStats">
                <div><dt>Talk</dt><dd>{pct(x.talk_share)}%</dd></div>
                <div><dt>On agenda</dt><dd>{x.on_topic != null ? `${pct(x.on_topic)}%` : "–"}</dd></div>
                <div><dt>Tone</dt><dd>{personTone(x.tone)}</dd></div>
                {x.value_share != null && <div><dt>Useful talk</dt><dd>{pct(x.value_share)}%</dd></div>}
              </dl>
            </div>
            <div className="score" style={{ color: TONE_COLOR[ratingTone(x.rating)] }}>
              <b>{x.rating}</b>
              <div className="track"><i style={{ width: `${x.rating}%`, background: "currentColor" }} /></div>
            </div>
          </li>
        ))}
      </ol>}
      {r.stats.some(x => !x.named) && <p className="hint foot">Unnamed voices stay out of the people overview. Name them on the Internal tab, or have people say “My name is…”.</p>}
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
