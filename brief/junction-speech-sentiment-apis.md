# Speech APIs for the Meeting Room Honesty Box (Junction 2026)
Researched 13 Nov 2026 (Europe/Helsinki). All claims below come from official pages fetched today unless marked **[UNVERIFIED]**. Vendor accuracy numbers are the vendors' own claims.

Need: meeting-room audio from one ESP32 mic → who spoke and talk time (diarization), tone (shouting/tense vs. collaborative), action items/summary, ideally live.

## Bottom line
- **Best single API: AssemblyAI.** It's the only one that does real-time diarization, per-sentence sentiment tagged by speaker, and summaries/LLM over the transcript, all under one key. You get $50 free credit with no card.
- **Best combo for accuracy on "tone": AssemblyAI (or ElevenLabs Scribe v3 Live) for transcript and speakers, plus Hume Audio Decisions on 1–5 min chunks for voice-based tone, plus the device's own loudness (dB) for shouting.** Text sentiment alone will miss "polite words, angry voice."
- **Best sponsor-prize combo: ElevenLabs Scribe v3 Live (diarize=true) + Gemini API (emotion, action items, "should've been an email") + ElevenLabs TTS for the spoken verdict.** That qualifies for both MLH "Best Use of ElevenLabs" and "Best Use of Gemini API" (https://hack.mlh.io/junction-40/prizes, fetched).
- **Important:** none of these can tell "shouting" reliably from text. Compute RMS/dB on the ESP32 or server per speaker turn. It's free, instant, and objective.

## 1. AssemblyAI (third party): best all-in-one
- **Streaming diarization:** `speaker_labels: true` on the WebSocket (`wss://streaming.assemblyai.com/v3/ws`), model `universal-3-6-pro`. Each Turn has `speaker_label`, each word has `speaker`, and accuracy improves over the session. https://www.assemblyai.com/docs/streaming/label-speakers-and-separate-channels
- **Sentiment analysis** (`sentiment_analysis: true`): POSITIVE/NEUTRAL/NEGATIVE + confidence per sentence, with `speaker` when diarization is on. It's **text-based**; the docs say it "is based on the interpretation of the transcript." It's shown on the pre-recorded API. https://www.assemblyai.com/docs/speech-understanding/sentiment-analysis
- **Summaries/action items:** Summarization add-on, or LLM Gateway (Claude/GPT/Gemini, per-token). There's an official "Real-time meeting assistant" example that streams the mic and generates summaries after each turn: https://www.assemblyai.com/docs/getting-started/end-to-end-examples/real-time-meeting-assistant
- **Pricing** (https://www.assemblyai.com/pricing, updated 2026-11-10):
  - Streaming: Universal-3.6 Pro Realtime $0.45/hr, plus streaming diarization +$0.12/hr.
  - Pre-recorded: Universal-3.5 Pro $0.21/hr, plus diarization +$0.02/hr, sentiment +$0.02/hr, summarization +$0.02–0.07/hr.
  - $50 free credits, no card. Free tier allows 5 new streams/min.
- **Accuracy claim (vendor, Sept 2026):** Universal-3.5 Pro ranks #1 on diarization error rate (12.2%, 9 systems) and English WER 4.99%.
- **SDKs:** Python `pip install assemblyai` and JS `npm install assemblyai`.
- **Caveat:** sentiment is text-only and I could only confirm it for the pre-recorded/async API. For live tone, run sentiment on the batch transcript every few minutes, or use the LLM Gateway.

## 2. ElevenLabs Scribe (Junction/MLH sponsor)
- **Docs:** https://elevenlabs.io/docs/capabilities/speech-to-text
- **Scribe v3 (batch):** diarization up to 32 speakers, word timestamps, entity detection, keyterms, 90+ languages.
- **Scribe v3 Live (realtime WebSocket):** realtime diarization with `diarize=true`. Draft speaker labels show in partials, then a diarized transcript follows each commit.
- **Audio events:** the response word type `audio_event` marks "non-speech sounds like laughter or applause," which is useful for a "collaborative" signal.
- **No sentiment/emotion feature is listed** in the STT docs.
- **Pricing** (https://elevenlabs.io/pricing/api): Scribe v3 $0.20/hr, Scribe v3 Live $0.22/hr. The pricing page says "Lowest diarization error we tested" (vendor claim). Silence is billed.
- **Hackathon credits:** MLH "Best Use of ElevenLabs" (prize: wireless earbuds) has a "Log In To Claim Code" button at https://hack.mlh.io/junction-40/prizes, which mlh.link/junction-26 redirects to. **[UNVERIFIED: the code's amount; it needs an MLH login.]**

## 3. Gemini API (Google DeepMind sponsor, MLH "Best Use of Gemini API")
- **Docs:** https://ai.google.dev/gemini-api/docs/audio
- The docs list "Speaker diarization" and "Emotion detection in speech" as use cases. The official example uses structured output to return `{speaker, timestamp, content, emotion: happy|sad|angry|neutral}`, plus a summary. You can extend the schema with action items, `should_have_been_email`, and a per-speaker tone.
- **Limits:** 32 tokens per second of audio (1 min = 1,920 tokens), max 9.5 h per prompt. It's a batch request, not streaming STT; the docs point to the Live API or Google Cloud STT for realtime.
- **Pricing** (https://ai.google.dev/gemini-api/docs/pricing): `gemini-4-hydrogen` has a free tier. Paid is $1.50/1M input tokens, roughly $0.17 per audio hour of input plus output.
- **Caveats:** this is an LLM judging the audio. Timestamps are MM:SS and speaker labels come from the LLM, so it's less precise for exact talk-time than a dedicated diarizer. Emotion is listened-to (audio-native), which is better than text-only. Use it per 2–5 min chunk.

## 4. Hume AI (third party): best for voice-based tone
- **NEW Audio Decisions API:** https://dev.hume.ai/audio-decisions/docs/overview
  - Send MP3/WAV (1 s–5 min) plus plain-language questions. You get probabilities back (yes/no, choice, 1–5 score, time spans) and no transcript.
  - Questions can cover how speech sounds (frustration), what's said, or other sounds.
  - Writing guide (https://dev.hume.ai/audio-decisions/docs/writing-questions): name the person in `context` for multi-person audio, and ask one yes/no question per emotion. Spans are most reliable for vocal bursts like laughs and sighs.
  - Example questions: "Is anyone shouting?", "How tense does the conversation sound? (1–5)", "Do the speakers sound collaborative?", "Is anyone laughing? (span)".
  - Python and TS SDKs auto-split recordings over 5 min. REST only.
- **Expression Measurement API:** https://dev.hume.ai/docs/expression-measurement/overview and /audio
  - Upload (`POST /v1/expression/audio/file`, up to 25 MB) or realtime WebSocket (`/v1/expression/audio/realtime`).
  - Scores 415 expressions and 190 voice attributes per speech window. Audio format is 16 kHz mono PCM16. 50+ languages.
  - **Big caveat:** "The audio model measures one speaker at a time… record each speaker on an isolated channel." A single room mic with several people breaks this, so prefer Audio Decisions or diarize first and slice per speaker.
- **Pricing:** billed per second of media sent (https://dev.hume.ai/expression-measurement/docs/billing). **[UNVERIFIED: the $ rate and free credits; not on the pages fetched.]**

## 5. Deepgram (third party)
- **Diarization** works in streaming and pre-recorded: https://developers.deepgram.com/docs/stt-streaming-feature-overview
- **Sentiment, intents, topics, summarization:** pre-recorded only and English only. The Intelligence feature matrix says "Streaming: No." https://developers.deepgram.com/docs/stt-intelligence-feature-overview
- **Sentiment** is a −1 to 1 score at word, sentence, utterance, and paragraph level, plus an average. It's text-based. https://developers.deepgram.com/docs/sentiment-analysis
- **Pricing** (https://deepgram.com/pricing): $200 free credit, no card, doesn't expire. Streaming Nova-3 is $0.46/hr and diarization adds $0.0020/min.
- **Verdict:** solid, but tone features are batch-only and text-only.

## 6. Speechmatics (third party)
- **Sentiment:** batch only, via `sentiment_analysis_config`, returning positive/negative/neutral. https://docs.speechmatics.com/speech-to-text/batch/speech-intelligence/sentiment-analysis.md
- Diarization works in batch and realtime. Summaries, topics, and chapters are batch.
- **Pricing** (https://www.speechmatics.com/pricing): from $0.12/hr, with $100 free credits and no card. Sentiment +$0.09/hr, summaries +$0.09/hr.

## 7. Rev.ai (third party)
- Separate Sentiment Analysis API at $0.0008 per 10 words. Transcription is $0.20/hr (English). Free credits equal 5 hours of Reverb ASR. https://www.rev.ai/pricing
- It's text-based and an older stack, so it's not recommended here.

## 8. Self-host on Modal (sponsor) with NVIDIA Nemotron (sponsor)
- **Modal:** the Starter plan includes $30/month free credits (https://modal.com/pricing).
- **NVIDIA Nemotron speech:**
  - Nemotron 3 Diarization: open weights, streaming or offline, up to 8 speakers, latency down to 80 ms. https://huggingface.co/nvidia/Nemotron-3-Diarization (seen via search; the page responded 200).
  - Nemotron 3.5 Transcribe (Oct 28, 2026): speaker-attributed "rich transcription," 40 languages, up to 1 h recordings, OpenMDW license. https://research.nvidia.com/labs/nemotron/NVIDIA-Nemotron-3.5-Transcribe/
- **[UNVERIFIED]** whether its "rich transcription" includes emotion tags.
- **Verdict:** this fits the "Best Use of Nemotron" prize, but GPU setup costs hours of a 48 h hackathon. Only worth it if someone on the team already knows NeMo.

## 9. Symbl.ai
- symbl.ai returned HTTP 500 when fetched. **[UNVERIFIED / likely not viable]**

## Recommended build (fast + accurate)
1. ESP32 streams 16 kHz PCM to the backend. It also sends a per-second RMS/dB value, which gives you objective "shouting."
2. The backend forwards audio to **AssemblyAI streaming** (`universal-3-6-pro`, `speaker_labels: true`). Sum talk-time per `speaker_label` live and fire the "running over" and "one person dominates" alerts.
3. Every 2–5 min, send the buffered chunk to **Hume Audio Decisions** (tense / shouting / collaborative / laughter), **or** to **Gemini** with a JSON schema (emotion per segment). Gemini also covers the sponsor prize.
4. At meeting end, send the transcript to Gemini (or the AssemblyAI LLM Gateway) for action items, a "should've been an email" verdict, and a summary. Optionally speak the verdict with ElevenLabs TTS.
- **Sponsor-maximizing swap:** in step 2, use ElevenLabs Scribe v3 Live with `diarize=true` instead of AssemblyAI.
