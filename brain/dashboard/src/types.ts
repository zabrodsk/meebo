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
export type Meeting = {
  id: string; title: string; source: string; people: number; minutes: number; remaining_s: number; paused: boolean;
  headcount: number; invitees: string[]; talk_share: Record<string, number>; drift: Drift[];
  focus?: number | null; on_topic_share?: number | null;
  speakers?: { id: string; name: string; assigned_name: string }[];
  rating_people?: string[]; named_ratings?: { name: string; score: number }[];
  transcript: Line[]; moods?: Mood[]; tone?: number | null; actions: Note[]; parked: Note[]; nudges: (Note & { spoken: boolean })[];
  ended_at?: number | null; wrap?: Wrap | null; score?: number | null; ratings: number[];
};
export type History = { id?: string; title: string; email?: boolean; started_at: number; minutes_actual: number; minutes_planned: number; ratings: number[]; score?: number | null };
export type State = {
  phase: string; muted: boolean; demo: boolean; stt?: string; llm?: string | null; tts: boolean; partial?: string; rating_busy?: boolean;
  device: { connected: boolean; id?: string; transport?: string };
  env?: { temp_c?: number | null; rh?: number | null }; level?: { rms: number };
  meeting: Meeting | null; history: History[];
  calendar?: CalendarEvent[]; calendar_source?: "teams" | "fake" | "graph" | "off"; teams?: Teams;
};
// One calendar event (calendar_graph.py). Times are Unix seconds; source, organizer and join_url come with the mock Teams calendar.
export type CalendarEvent = {
  id: string; title: string; agenda: string; start: number; end: number; invitees: string[];
  source?: string; organizer?: string; join_url?: string;
};
// The mock Microsoft Teams connection; events is today's full agenda while connected, on_box the event the box shows.
export type Teams = { connected: boolean; account: string | null; connected_at: number | null; events?: CalendarEvent[]; on_box?: string | null };
