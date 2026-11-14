// The shape of Room.state() in meebo/room.py, as the dashboard reads it.
// One timeline point (a status change, or every 10 s); score is the live on-topic score then, 0–100.
export type Drift = { t: number; status: "on_topic" | "drifting" | "off_topic"; score?: number; topic?: string; reason?: string };
export type Note = { text: string; t: number };
// Gemini's per-line emotion; "" on live Scribe lines.
export type Emotion = "" | "neutral" | "calm" | "positive" | "laughing" | "excited" | "bored" | "sad"
  | "tense" | "frustrated" | "sarcastic" | "angry" | "aggressive" | "shouting";
export type Line = { t?: number; speaker: string; speaker_id?: string; text: string; emotion?: Emotion | string; intensity?: number };
// One per Gemini chunk (every 10 min).
export type Mood = { t0: number; t1: number; overall?: string; tension?: number; aggression?: boolean; shouting?: boolean; summary?: string };
export type Wrap = {
  summary?: string; tone?: string; email_reason?: string; should_have_been_email?: boolean | null;
  decisions?: string[]; action_items?: string[]; email?: { subject: string; body: string } | null;
};
// One person in a meeting (meeting.py speaker_stats): best rating first. on_topic and tone are 0–1, null without data.
export type SpeakerStat = {
  name: string; named: boolean; rating: number; tag: string; why: string; talk_s: number; talk_share: number; words: number;
  on_topic: number | null; tone: number | null; value_share: number | null; emotions: Record<string, number>;
};
// The meeting score's parts, each 0–1 as it counts (meeting.py score_parts); a part without data is missing.
export type ScoreParts = Partial<Record<"on_topic" | "balance" | "tone" | "on_time" | "room", number>>;
export type Meeting = {
  id: string; title: string; source: string; people: number; minutes: number; remaining_s: number; paused: boolean;
  headcount: number; invitees: string[]; talk_share: Record<string, number>; drift: Drift[];
  focus?: number | null; on_topic_share?: number | null;
  speakers?: { id: string; name: string; assigned_name: string }[]; speaker_stats?: SpeakerStat[];
  started_at: number; elapsed_s: number; organizer?: string; score_parts?: ScoreParts;
  rating_people?: string[]; named_ratings?: { name: string; score: number }[];
  live_mood?: (Mood & { heated: boolean; expires_at: number; latency_ms?: number }) | null;
  transcript: Line[]; moods?: Mood[]; tone?: number | null; actions: Note[]; parked: Note[]; nudges: (Note & { spoken: boolean })[];
  ended_at?: number | null; wrap?: Wrap | null; score?: number | null; ratings: number[];
};
export type History = {
  id?: string; title: string; email?: boolean; started_at: number; ended_at?: number | null; minutes_actual: number; minutes_planned: number;
  ratings: number[]; score?: number | null; headcount?: number; on_topic_share?: number | null; tone?: number | null; summary?: string | null;
  speaker_stats?: SpeakerStat[]; organizer?: string; invitees?: string[]; score_parts?: ScoreParts;
};
// GET /api/insights?days= (insights.py overview). People are keyed by first name without accents; names maps key -> shown name.
export type Kpi = { meetings: number; score: number | null; hours: number; lost_hours: number; lost_eur: number; over: number; email: number; bad: number };
export type Series = { title: string; organizer: string; runs: number; score: number; lost_hours: number; hours: number; email: number; weakness: string; advice: string; last_id: string };
export type PersonRow = {
  key: string; name: string; organized: number; org_score: number | null; org_trend: number | null; org_weakness: string; org_over_min: number; org_email: number;
  attended: number; att_score: number | null; lost_hours: number; lost_in: string; contribution: number | null;
};
export type OverviewMeeting = { id: string; title: string; started_at: number; score: number; organizer: string; attendees: string[]; minutes: number; planned: number; email: boolean; hours: number; bad: boolean };
export type Overview = {
  days: number; hourly_eur: number; bad_below: number; kpis: Kpi; prev: Kpi;
  weeks: { start: number; meetings: number; score: number | null; lost_hours: number }[];
  series: Series[]; people: PersonRow[]; meetings: OverviewMeeting[]; names: Record<string, string>;
};
// A named person across the kept meetings (room.py leaderboard); best is how often they topped a meeting.
export type Leader = { name: string; meetings: number; rating: number; last: number; on_topic: number | null; talk_min: number; best: number };
export type State = {
  phase: string; muted: boolean; demo: boolean; stt?: string; llm?: string | null; tts: boolean; partial?: string; rating_busy?: boolean;
  device: { connected: boolean; id?: string; transport?: string };
  env?: { temp_c?: number | null; rh?: number | null }; level?: { rms: number };
  meeting: Meeting | null; history: History[]; leaderboard?: Leader[];
  calendar?: CalendarEvent[]; calendar_source?: "teams" | "fake" | "graph" | "off"; teams?: Teams;
};
// One calendar event (calendar_graph.py). Times are Unix seconds; source, organizer and join_url come with the mock Teams calendar.
export type CalendarEvent = {
  id: string; title: string; agenda: string; start: number; end: number; invitees: string[];
  source?: string; organizer?: string; join_url?: string;
};
// The mock Microsoft Teams connection; events is today's full agenda while connected, on_box the event the box shows.
export type Teams = { connected: boolean; account: string | null; connected_at: number | null; events?: CalendarEvent[]; on_box?: string | null };
