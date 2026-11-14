# Junction 2026: inference / compute sponsors, and a Teams calendar connector

Verified 13 Nov 2026, evening, Europe/Helsinki. Sources are the Junction platform challenge texts captured the same day (`/workspace/junction-platform-challenges-13nov.md`), official sponsor pages, and Microsoft Graph documentation. Credit amounts are quoted only when a source states them. Anything not published is marked unconfirmed.

The speech-sentiment provider (Gemini, Hume, or AssemblyAI) is out of scope here. This note is about where the always-on "brain" should run, and how to pull Teams/Outlook agenda data.

---

## Recommendation

**Use Verda as the brain host. Keep Modal as the backup, and claim both credit packs tonight.**

Verda is the best fit for a long-running meeting box:

- Every Junction team gets credits, for any challenge, not only Verda's bounty. Claim via Junction Platform → Hackerpacks → Verda, then redeem the coupon in the Verda console.
- You can deploy a **CPU instance** (a normal VM you SSH into) and keep a WebSocket or HTTP endpoint open so the ESP32 can stream audio all weekend. That matches "run the brain in a VM."
- The same account also has an **OpenAI-compatible Inference API** (`https://inference.verda.com/v1`) with Kimi K3.1 Pro, plus GPU instances if you later want to self-host a model, and a **NVIDIA Nemotron endpoint hosted by Verda**.
- Using any Verda service on the project you already plan to build (Atech box + ElevenLabs) counts toward **Best Use of Verda**.
- Engineers are on site all weekend at **3rd floor, booth 6**. The getting-started workshop was Friday 13 Nov 20:30 (Europe/Helsinki), loft, 4th floor.

**Backup: Modal.** Every participant gets a confirmed **$100** in CPU and GPU credits (so $200 for a two-person team). Credits last one year. Modal gives you a public URL, WebSockets, WebRTC, and ready-made speech-to-text examples, and it counts toward **Best Use of Modal** ($2,000 cash + $3,000 credits for first place). It is serverless and scales to zero, so an always-on stream needs a warm container or you will feel cold starts. A weekend of always-on GPU can also burn the $200 quickly; a small always-on CPU endpoint that calls hosted STT/LLM APIs is the safer Modal pattern.

Claim Modal even if you standardise on Verda. The two do not conflict, and Modal is the fastest fallback if Verda credits are delayed or an instance is slow to provision.

Also worth claiming, but these are APIs, not a VM: OpenAI **$100 per participant**, and Gemini API credits for up to 400 teams (dollar amount not published). NVIDIA Build is a free, rate-limited Nemotron API.

**Unconfirmed, do not plan around it:** the exact dollar value of the Verda team credits; the Vultr MLH credit amount; the Gemini participant credit amount.

---

## 1. Junction sponsors that offer inference, GPUs, VMs, or cloud credits

### 1.1 Verda — recommended

| | |
|---|---|
| Role | Main sponsor, owns the AI Infrastructure Track |
| Challenge | [Best Use of Verda](https://hackjunction.app/participate/45/tech-challenges/56) (tech challenge 56). Eligible if you solve any Junction challenge using any Verda service. |
| What you get | Credits for **every team**, usable on all Verda Cloud Platform services: CPU instances (host the agent/backend), GPU instances and Instant Clusters, Inference API for open-weight models, auto-scaling containers, batch jobs, S3-compatible storage, and a NVIDIA Nemotron endpoint hosted by Verda. |
| Credit amount | **Not published.** Official wording is only "free credits for every team." Do not invent a number. Ask at the booth or after the Hackerpack form. |
| How to claim | Official blog: log in to the Junction Platform, go to **Hackerpacks**, find Verda, and fill out the form. The challenge page also says: scan the QR code on your table, or go to [verda.com/blog/junction-2026](https://verda.com/blog/junction-2026). Redeem the coupon in the Verda console: Project Dashboard → Billing & settings → Top-up → Credit coupon. Create the shared project first and invite Tomas before either of you redeems, so both coupons land on one project. Docs: [How to Redeem Credits](https://docs.verda.com/resources/obtaining-free-credits/how-to-redeem-credits/). |
| Booth / workshop | 3rd floor, **booth 6** (behind the main stage). Workshop: Friday 13 Nov 20:30, loft. Keynote: Sunday 15 Nov 14:10. Support: Junction Discord, or the chat icon on verda.com / the console. |
| Fit for the brain | **Strong.** A CPU instance is a real VM: SSH in, run a Python/Node server, keep the ESP32 audio stream, call ElevenLabs, call your STT/LLM provider, and push nudges back to the speaker. [Instance setup docs](https://docs.verda.com/cpu-and-gpu-instances/set-up-a-gpu-instance/) cover CPU and GPU VMs (Ubuntu, SSH keys, startup script, EU data centers, 100% renewable). The Inference API is a good home for the agenda-drift LLM: OpenAI SDK, streaming supported, tool calling and JSON mode on models that list those features. **It is not a speech API.** Audio endpoints return `404 endpoint_not_supported` ([OpenAI compatibility](https://docs.verda.com/inference/openai-compatibility/)). STT still comes from Gemini, Hume, AssemblyAI, or a model you host on a Verda GPU. |
| Challenge prize | Yes, if Verda is used in a meaningful way and you document the process (summary link in their Discord). Judging: ambition, fit, working prototype, path to scale (25% each). **Prize discrepancy to flag:** the Junction challenge page says **$10,000 / $2,500 / $2,500 USD** in cloud credits (1st also gets hoodies). Verda's own blog says **10,000 / 2,500 / 2,500 EUR**. Use the platform page as the submission source of truth, and confirm currency at the booth. |

### 1.2 Modal — backup, claim tonight anyway

| | |
|---|---|
| Role | Tech partner |
| Challenge | [Best use of Modal](https://hackjunction.app/participate/45/tech-challenges/40) (tech challenge 40). Entered on top of your main challenge. |
| What you get | Serverless CPUs and GPUs (T4, L4, A10, L40S, A100 40/80 GB, RTX PRO 6000, H100, H200, B200, B300), billed per second, scale to zero. Python SDK (`pip install modal`), public web endpoints (FastAPI, **WebSockets, WebRTC**), Sandboxes, Volumes, and starter examples for **LLM serving, speech-to-text, text-to-speech**, vision, RAG, and agents. Also listed as a Gemma hosting path in the Gemma challenge. |
| Credit amount | **$100 per participant**, confirmed. Valid **one year** from redemption. |
| How to claim | Sign up at [modal.com](https://modal.com), then redeem at [https://modal.fillout.com/t/qMXCmRGseUus?code=VVX-2QX-8HW](https://modal.fillout.com/t/qMXCmRGseUus?code=VVX-2QX-8HW) with code **VVX-2QX-8HW**. |
| Booth / workshop | Modal booth all weekend; mentors on Junction Discord. Main contact: Filip Makraduli, Developer Relations. Kick-off workshop at the booth, announced on Discord. Official schedule also lists a Modal workshop Saturday 14 Nov 13:30, loft, 4th floor ([2026.hackjunction.com](https://2026.hackjunction.com/)). |
| Fit for the brain | **Strong for inference, slightly weaker as a 48-hour always-on VM.** WebSockets/WebRTC and STT examples are exactly what a live audio brain needs, and `modal deploy` gives judges a public URL. Because it scales to zero, you should pin a minimum container or keep a small CPU web endpoint warm, and be careful with always-on GPUs against a $200 team budget. Fine as the whole brain, or as a GPU sidecar next to a Verda VM. |
| Challenge prize | Yes, if Modal does the heavy lifting. 1st: **$2,000 cash + $3,000 Modal credits**. Judging: effective use of Modal 40%, technical ambition 25%, impact 20%, demo 15%. Only first place is listed on the challenge page. |

### 1.3 Other verified compute or inference offers

**NVIDIA Nemotron** — [tech challenge 46](https://hackjunction.app/participate/45/tech-challenges/46). Not a VM grant. Free hosted, OpenAI-compatible API at `https://integrate.api.nvidia.com/v1` (example model in the brief: `nvidia/nemotron-3.5-lightning-30b-a3b`). The brief says the free tier is rate-limited; it cites developer forums at about 40 requests per minute per key, so treat that figure as second-hand. OpenRouter and Hugging Face weights are also listed. The same model is also offered as a **Verda-hosted endpoint**. To enter the bounty you must use **Nemotron 3.5 Super VL** in a working solution. Prize: two teams each get an RTX 5080. Support at the NVIDIA table; contacts Elliot Winch (`ewinch@nvidia.com`), mentors Maxime Pariente and Ryan Reese. Good as the agenda-drift LLM if you also want the Nemotron prize, not as the always-on server.

**OpenAI** — [Best Use of Codex](https://hackjunction.app/participate/45/tech-challenges/49), tech challenge 49. **$100 in credits per participant**, "through unique redemption links distributed by Junction." The 13 Nov challenge page says "The redemption links can be found here," but the captured page did not include a working URL (likely a platform hyperlink). Get the links from the Junction Platform or the OpenAI / Junction staff booth. This is API credit, not a VM. The Codex challenge is about using Codex in development; the credits are still usable as model API credit. Prizes: $10,000 / $5,000 / $2,500 API credits.

**Google DeepMind, Gemini API** — [Best Use of Gemini API](https://hackjunction.app/participate/45/tech-challenges/48), tech challenge 48. Gemini API credits for **up to 400 participating teams**. **Dollar amount not published.** "Eligible teams will receive instructions for accessing their accounts during the event." Keys are created in Google AI Studio. Restricted to participants **aged 18 or older**. Booth plus a "Build with Google DeepMind" workshop on Friday (schedule: 20:00, loft). Prize: 1st €4,000 plus **$1,000 in Google Cloud credits per team member**; 2nd €2,000; 3rd €1,000. The Google Cloud credits are a **winner prize**, not a participant grant. I did not find a general GCP credit pack for all Junction 2026 teams (unlike Junction 2025).

**Google DeepMind, Gemma** — [Best Use of Gemma](https://hackjunction.app/participate/45/tech-challenges/47), tech challenge 47. No separate credit figure on the challenge page. Hosting paths listed: Featherless AI (hosted API), Modal, Verda, Google AI Studio, Hugging Face. The page says to "check the partner resources available in the Junction Hackerpack for any event-specific credits." I could not open the live Hackerpack in this pass, so **Featherless or Gemma-specific credits are unconfirmed**. Prize: €1,000 each for the top 3 teams, unranked.

**Hostinger** — [Decode the Noise](https://hackjunction.app/participate/45/challenges/357), main challenge 357, Agentic AI Track. **Gated to teams working on that challenge**, not a general compute grant. Those teams get, free for 1 month: a **VPS (KVM 2)** per team (2 vCPU, 8 GB RAM, 100 GB NVMe, 8 TB bandwidth, root, Docker, free domain, one-click Ollama/n8n/Node/Python), plus **Hostinger AI Router credits** (one shared key for 150+ models: Anthropic, OpenAI, DeepSeek, Mistral, xAI, and more; amount not published), AI Builder for a month, and the Hostinger Connector/API/CLI. Mentors at the Hostinger booth. The meeting-box project does not match this challenge, so do not plan the brain on this VPS unless you also enter Decode the Noise and deploy that project on Hostinger.

**Vultr (via MLH)** — [Best Use of Vultr](https://hackjunction.app/participate/45/tech-challenges/54), tech challenge 54. Cloud compute and Cloud GPUs. The challenge and [MLH Vultr partner page](https://www.mlh.com/partners/vultr) say "claim your free cloud credits" but **do not state the amount**. Claim path: register at [mlh.link/vultr-discover](https://mlh.link/vultr-discover) for a promo code (students: School Name as Company, Student as Job Title), then apply it in Vultr billing. Build guide: [mlh.link/vultr](https://mlh.link/vultr). Prize is an M5Stack mini programmable monitor, not credits. A usable VM fallback if Verda/Modal stall, but do not budget around an unpublished credit value. Vultr's own docs also note that adding a promo code typically requires a payment method on the account.

**Aiven** — [Best Use of Aiven](https://hackjunction.app/participate/45/tech-challenges/43), tech challenge 43. **$50** in free credits on signup. Services: Aiven Runtime (host an app or agent), PostgreSQL, Valkey, Kafka, ClickHouse, OpenSearch. Mentors on site. This is managed data/runtime, not GPU inference. $50 is tight for an always-on brain. Worth it later if you want a Postgres store for meeting scores, not as the primary compute pick. Prize: €1,000 / €750 / €500.

### 1.4 Looked at, not suitable as the brain

- **Intel x Ignite Next** Physical AI challenge: "Cloud GPU instances for policy training" are for teams at their robot-arm stations, not a general credit pack.
- **Aalto Aaltonomous**: GPU power is "compute from Verda" for that robot challenge, not a separate grant.
- **MariaDB / UpCloud**: €1,000 in UpCloud credits is a **winner prize only**.
- **MongoDB Atlas** (MLH): $50 student credit or the free tier. Database, not inference.
- **ElevenLabs** (MLH): already in the product plan for spoken nudges and the Wrapped recap. It is TTS, not compute for the brain. Credits: see [mlh.link/elevenlabs](https://mlh.link/elevenlabs); amount not re-verified in this pass.
- **Cala, Exa, Context.dev, AfterQuery**: API or data credits, not VMs or general inference hosts.

### 1.5 Suggested claim order tonight

1. Verda Hackerpack form, then redeem on one shared project, then deploy a small CPU instance and open a port or reverse proxy.
2. Modal signup + code `VVX-2QX-8HW`, so the backup is live.
3. OpenAI unique links from the Junction Platform.
4. Gemini instructions from the DeepMind booth, if they are still handing them out (18+ only, 400-team cap).
5. Optionally NVIDIA Build keys if you want Nemotron as a candidate LLM.

---

## 2. Teams / Outlook calendar via Microsoft Graph

The clean hackathon path is **Microsoft Graph** with a public-client Entra app and **device-code flow**. One teammate signs in on their phone; the brain then reads upcoming meetings.

### 2.1 What to call

Use a calendar view (expands recurring meetings into instances), not a raw `/me/events` list:

```http
GET https://graph.microsoft.com/v1.0/me/calendarView?startDateTime=2026-11-13T00:00:00+02:00&endDateTime=2026-11-16T00:00:00+02:00
Prefer: outlook.timezone="Europe/Helsinki"
Prefer: outlook.body-content-type="text"
```

Docs: [List calendarView](https://learn.microsoft.com/en-us/graph/api/user-list-calendarview?view=graph-rest-1.0).

From each `event` you can take:

- Title: `subject`
- Time: `start`, `end` (and `isAllDay`)
- Agenda / description: `body` (request `Calendars.Read`; see below) or `bodyPreview` as a weaker fallback
- Attendees: `attendees`
- Join link: `onlineMeeting.joinUrl` (preferred) or `onlineMeetingUrl`
- Whether it is a Teams meeting: `isOnlineMeeting`, `onlineMeetingProvider`

Event shape: [event resource](https://learn.microsoft.com/en-us/graph/api/resources/event?view=graph-rest-1.0). Join URL field: [onlineMeetingInfo](https://learn.microsoft.com/en-us/graph/api/resources/onlinemeetinginfo?view=graph-rest-1.0). Calendar-based Teams meetings: [Create or set an event as an online meeting](https://learn.microsoft.com/en-us/graph/outlook-calendar-online-meetings).

**Permission for the demo:** delegated **`Calendars.Read`**. Least-privileged for calendarView is `Calendars.ReadBasic`, but that permission is defined as reading events **"except for properties such as body, attachments, and extensions"** ([Calendars.ReadBasic](https://graphpermissions.merill.net/permission/Calendars.ReadBasic); same wording in the [Microsoft Graph permissions reference](https://learn.microsoft.com/en-us/graph/permissions-reference)). You need the agenda text, so use `Calendars.Read`. Delegated `Calendars.Read` does **not** require admin consent. Also request `offline_access` so the brain can refresh the token over the weekend, plus `User.Read`.

### 2.2 Personal vs work account

| Need | Personal Microsoft account (outlook.com / hotmail / live, or a free Microsoft account) | Work or school (Microsoft 365 / Entra) account |
|---|---|---|
| Calendar title, time, body, attendees | Yes, with delegated `Calendars.Read`. calendarView supports personal accounts. | Yes |
| Device-code sign-in | Yes, since MSAL.NET 4.5, using tenant `/common` or `/consumers`. Official protocol: [OAuth 2.0 device authorization grant](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-device-code). If the user is on a personal account, Microsoft may ask them to sign in again to transfer state to the device. | Yes, `/organizations` or `/common` |
| Teams join link on the event | Unreliable. The calendar online-meeting docs describe organisations that have Teams (or Skype) as a provider, typically Microsoft 365 business/enterprise. | Yes, `onlineMeeting.joinUrl` on calendar-backed Teams meetings |
| `GET /me/onlineMeetings` (lookup by join URL, meeting id, etc.) | **Not supported** for personal accounts. [Get onlineMeeting](https://learn.microsoft.com/en-us/graph/api/onlinemeeting-get?view=graph-rest-1.0&tabs=http) requires `OnlineMeetings.Read` and a work or school account. | Yes |
| Teams meeting transcripts | **Not supported** for personal accounts. | Possible, with caveats in §2.4 |

**Practical advice:** if either of you has a work Microsoft 365 account that already has Teams meetings, sign in with that. A personal Outlook login is enough for a title/time/agenda demo, and you can paste a Teams link into the event body. For a convincing "this meeting, these attendees, this join link, and later the official transcript" demo, you need a work tenant.

If you do not have a work tenant you control, a [Microsoft 365 Developer Program](https://developer.microsoft.com/en-us/microsoft-365/dev-program) sandbox is the usual hackathon workaround (you are the admin, so you can also consent to transcript permissions). Availability of new developer tenants changes over time; if signup is closed, use personal calendar + a hardcoded demo agenda as fallback.

A teammate's company account may block unofficial apps, or an admin may have to consent to transcript scopes. Do not depend on a locked-down corporate tenant.

### 2.3 Fastest setup (device-code flow)

1. Go to [Microsoft Entra admin center](https://entra.microsoft.com) → Identity → Applications → App registrations → New registration.
2. Name it something like "Junction Meeting Box." Supported account types: **"Accounts in any organizational directory and personal Microsoft accounts"** if you want both work and personal; or work-only if you already know you will use a work account.
3. Skip a redirect URI. Under Authentication, add the **Mobile and desktop applications** platform if asked, and turn on **Allow public client flows**. Device code only works for public clients.
4. API permissions → Microsoft Graph → Delegated: `Calendars.Read`, `offline_access`, `User.Read`. Do not start with application (app-only) permissions; those need admin consent and, for meetings, an application access policy.
5. Copy the Application (client) ID. There is no client secret in this flow.
6. From the brain (laptop or Verda VM), start device code. With the official protocol:

```http
POST https://login.microsoftonline.com/common/oauth2/v2.0/devicecode
Content-Type: application/x-www-form-urlencoded

client_id={APP_ID}
&scope=https://graph.microsoft.com/Calendars.Read offline_access User.Read
```

   The response includes `user_code`, `verification_uri` (usually `https://microsoft.com/devicelogin`), and `device_code`. Show the code on the box display or a laptop. The user signs in on their phone, then the app polls:

```http
POST https://login.microsoftonline.com/common/oauth2/v2.0/token
Content-Type: application/x-www-form-urlencoded

grant_type=urn:ietf:params:oauth:grant-type:device_code
&client_id={APP_ID}
&device_code={DEVICE_CODE}
```

   Prefer an MSAL library if you have one handy; it implements the same flow. Docs: [device code protocol](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-device-code), [MSAL.NET device code (personal accounts included)](https://learn.microsoft.com/en-us/entra/msal/dotnet/acquiring-tokens/desktop-mobile/device-code-flow).

7. Call calendarView with the access token as `Authorization: Bearer ...`. For a demo, create one Outlook/Teams meeting whose body is a short agenda ("1. Status 5 min, 2. Decision on X, 3. AOB") and use that as the live test.

No Azure paid subscription is required to register a public client app in a tenant you already have.

### 2.4 Bonus: Teams meeting transcripts

Graph can fetch official Teams transcripts **after** a meeting ends, but this is a bonus, not something to block the weekend on.

- List: `GET /me/onlineMeetings/{online-meeting-id}/transcripts`
- Content: the `transcriptContentUrl` on each `callTranscript` (or the `/transcripts/{id}/content` path)
- Docs: [List transcripts](https://learn.microsoft.com/en-us/graph/api/onlinemeeting-list-transcripts?view=graph-rest-1.0), [Fetch meeting transcripts and recordings](https://learn.microsoft.com/en-us/microsoftteams/platform/graph-api/meeting-transcripts/overview-transcripts)

**Permissions:** delegated **`OnlineMeetingTranscript.Read.All`** is the least-privileged scope for work or school accounts. Personal Microsoft accounts are **not supported**. This delegated permission **requires admin consent** ([permission listing](https://graphpermissions.merill.net/permission/OnlineMeetingTranscript.Read.All); also reported on [Microsoft Q&A](https://learn.microsoft.com/en-us/answers/questions/5543644/graph-api-get-all-transcripts-list-why-we-need-adm)). To resolve the meeting id from a calendar join link, also add **`OnlineMeetings.Read`** and call:

```http
GET https://graph.microsoft.com/v1.0/me/onlineMeetings?$filter=JoinWebUrl eq '{joinUrl}'
```

That lookup is also work/school only.

**Further limits, all documented:**

- Tenant admins can disable Graph access to transcripts; the API then returns `403` with inner code `GraphAccessToTranscriptsDisabled`. There is no app-side workaround.
- The meeting must not have expired (see Teams meeting limits).
- The list-transcripts API does not support meetings created with create onlineMeeting that were never on the user's calendar. Calendar-backed Teams meetings are the right kind.
- Transcripts appear after the meeting, so they cannot replace your live on-box STT. They are a possible post-meeting Wrapped input, or a check against your own transcript.
- Application permissions additionally need a tenant [application access policy](https://learn.microsoft.com/en-us/graph/cloud-communication-online-meeting-application-access-policy). Skip that for a prototype; stay on delegated + device code.

### 2.5 Suggested calendar plan for the demo

1. Tonight: register the Entra app, get device-code sign-in working, and print one upcoming meeting (subject, times, body, attendees, join URL) from a work account if you have one.
2. Build the live nudges and Wrapped against that agenda.
3. Only if a work tenant you admin is available, add transcript read as a post-meeting extra. Otherwise skip it; your own STT is the product.

---

## Sources

### Junction and sponsors

- Challenge texts: `/workspace/junction-platform-challenges-13nov.md` (captured 13 Nov 2026 from hackjunction.app event 45 detail pages)
- [Meet Verda at Junction 2026](https://verda.com/blog/junction-2026)
- [Verda: How to Redeem Credits](https://docs.verda.com/resources/obtaining-free-credits/how-to-redeem-credits/)
- [Verda Inference quickstart](https://docs.verda.com/inference/quickstart/)
- [Verda Inference OpenAI compatibility](https://docs.verda.com/inference/openai-compatibility/) (notes that audio endpoints are not supported)
- [Verda CPU/GPU instance setup](https://docs.verda.com/cpu-and-gpu-instances/set-up-a-gpu-instance/)
- [Junction 2026 site / schedule](https://2026.hackjunction.com/)
- [MLH Vultr partner page](https://www.mlh.com/partners/vultr)
- Modal claim form (from the official challenge page): https://modal.fillout.com/t/qMXCmRGseUus?code=VVX-2QX-8HW

### Microsoft Graph

- [List calendarView](https://learn.microsoft.com/en-us/graph/api/user-list-calendarview?view=graph-rest-1.0)
- [event resource](https://learn.microsoft.com/en-us/graph/api/resources/event?view=graph-rest-1.0)
- [onlineMeetingInfo](https://learn.microsoft.com/en-us/graph/api/resources/onlinemeetinginfo?view=graph-rest-1.0)
- [Outlook calendar online meetings](https://learn.microsoft.com/en-us/graph/outlook-calendar-online-meetings)
- [Graph permissions reference](https://learn.microsoft.com/en-us/graph/permissions-reference)
- [Calendars.ReadBasic description](https://graphpermissions.merill.net/permission/Calendars.ReadBasic)
- [OAuth 2.0 device authorization grant](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-device-code)
- [MSAL device code flow, including personal accounts](https://learn.microsoft.com/en-us/entra/msal/dotnet/acquiring-tokens/desktop-mobile/device-code-flow)
- [Get onlineMeeting](https://learn.microsoft.com/en-us/graph/api/onlinemeeting-get?view=graph-rest-1.0&tabs=http)
- [List transcripts](https://learn.microsoft.com/en-us/graph/api/onlinemeeting-list-transcripts?view=graph-rest-1.0)
- [Fetch Teams transcripts and recordings](https://learn.microsoft.com/en-us/microsoftteams/platform/graph-api/meeting-transcripts/overview-transcripts)
- [OnlineMeetingTranscript.Read.All](https://graphpermissions.merill.net/permission/OnlineMeetingTranscript.Read.All)

### Not confirmed in this pass

- Exact Verda participant credit amount
- Exact Vultr MLH credit amount
- Exact Gemini participant credit amount and the live redemption instructions
- The clickable OpenAI redemption-link URL (the challenge page referred to "here" without a captureable href)
- Whether the Junction Hackerpack adds Featherless or other unpublished credits
- Whether a Microsoft 365 Developer Program tenant can still be created today
