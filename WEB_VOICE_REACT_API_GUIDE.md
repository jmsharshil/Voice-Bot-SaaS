# AIA-NY Senior Wellness & Azure Voice Agent — React Integration Guide

This document defines the complete end-to-end backend APIs, WebSocket protocol, and audio format for the **AIA-NY Senior Wellness Program** and **Azure Voice Live Web Agent** (`web_voice_bot`).

> **Security Note:** All Azure Entra ID authentication (`AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`) and Foundry Voice Live connections are handled strictly on the Django backend. **Never** store or request Azure credentials in the React app.

---

## 1. Base URLs & CORS

- **Local Development**
  - HTTP API: `http://127.0.0.1:8000`
  - WebSocket: `ws://127.0.0.1:8000`
- **Production**
  - HTTP API: `https://<your-domain>`
  - WebSocket: `wss://<your-domain>`

*(Note: `http://localhost:5173` is already allowed in backend CORS. If your React app runs on a different local port such as `http://localhost:3000` or a new production domain, share that origin with the backend team to add to `CORS_ALLOWED_ORIGINS`.)*

---

## 2. End-to-End Frontend Flow

1. **New Senior Registration (`/register`)**
   - Submit **Name** and **Phone #** to `POST /api/members/register`.
   - Backend generates a member ID (`AIA-YYYY-NNNN`), records their initial check-in for today, and returns `201 Created` with `status: "Registered"`.
   - **Frontend Action:** Navigate/redirect the user to the **Voice Agent Page** and start a voice session (`POST /api/web-voice/session/start/` → connect to `websocket_url`).
2. **Existing Senior Check-In (`/checkin`)**
   - Submit **Name**, **Phone #**, and **method** (`"qr_scan"` | `"manual"`) to `POST /api/checkins`.
   - Backend records today's attendance (or returns `alreadyCheckedInToday: true` if already checked in today).
   - **Frontend Action:** Stay on the check-in page and show the confirmation message (do **not** redirect to the Voice Agent page).
3. **Admin Dashboard (`/admin-dashboard`)**
   - Fetch summary counts (`GET /api/admin/summary?date=YYYY-MM-DD`), registered members (`GET /api/members`), member details (`GET /api/members/:id`), and check-in records (`GET /api/checkins`).

---

## 3. Senior Wellness & Admin REST APIs

### 3.1 Register a New Senior
`POST /api/members/register`

**Request Body (`application/json`)**
```json
{
  "name": "Rajesh Kumar Kapoor",
  "phone": "516-555-0123"
}
```

**Response (`201 Created`)**
```json
{
  "status": "Registered",
  "member": {
    "id": "AIA-2026-1003",
    "name": "Rajesh Kumar Kapoor",
    "phone": "516-555-0123",
    "registeredAt": "2026-12-23T13:05:00.000Z"
  }
}
```

**Validation Error (`400 Bad Request`)**
```json
{
  "error": "Both name and phone are required"
}
```

---

### 3.2 Daily Check-In
`POST /api/checkins`

**Request Body (`application/json`)**
```json
{
  "name": "Meera Deshmukh",
  "phone": "516-555-0142",
  "method": "qr_scan"
}
```
> `method` values: `"qr_scan"` | `"manual"`

**Response (`201 Created` on new check-in, or `200 OK` if already checked in today)**
```json
{
  "alreadyCheckedInToday": false,
  "status": "Checked In",
  "record": {
    "id": "CHK-1798031100000",
    "memberId": "AIA-2026-1001",
    "memberName": "Meera Deshmukh",
    "phone": "516-555-0142",
    "timestamp": "2026-12-23T13:05:30.000Z",
    "dateKey": "2026-12-23",
    "method": "qr_scan",
    "status": "Checked In"
  }
}
```

**Validation Error (`400 Bad Request`)**
```json
{
  "error": "Both name and phone are required"
}
```

---

### 3.3 Admin Dashboard Summary Counts
`GET /api/admin/summary?date=2026-12-23` *(defaults to today if `date` is omitted)*

**Response (`200 OK`)**
```json
{
  "date": "2026-12-23",
  "totalPresentToday": 14,
  "totalRegistrations": 42,
  "totalCheckIns": 128
}
```

---

### 3.4 List All Registered Seniors (`Registration` Tab)
`GET /api/members`  
Optional query: `?search=kapoor` (filters by `name`, `phone`, or `id`)

**Response (`200 OK`)**
```json
{
  "members": [
    {
      "id": "AIA-2026-1001",
      "name": "Meera Deshmukh",
      "phone": "516-555-0142",
      "registeredAt": "2026-12-23T09:15:00.000Z",
      "status": "Checked In"
    }
  ]
}
```
> `status` is `"Checked In"` if the member has a check-in record for today, otherwise `"Registered"`.

---

### 3.5 Get Single Member Details
`GET /api/members/:id` *(e.g. `GET /api/members/AIA-2026-1001`)*

**Response (`200 OK`)**
```json
{
  "member": {
    "id": "AIA-2026-1001",
    "name": "Meera Deshmukh",
    "phone": "516-555-0142",
    "registeredAt": "2026-12-23T09:15:00.000Z"
  }
}
```

---

### 3.6 List Check-In Records (`Present Today` & `Check-In` Tabs)
`GET /api/checkins`
- Today's attendance: `GET /api/checkins?date=2026-12-23`
- All check-in history: `GET /api/checkins`
- Optional search: `?search=516`

**Response (`200 OK`)**
```json
{
  "checkIns": [
    {
      "id": "CHK-1798031100000",
      "memberId": "AIA-2026-1001",
      "memberName": "Meera Deshmukh",
      "phone": "516-555-0142",
      "timestamp": "2026-12-23T09:20:00.000Z",
      "dateKey": "2026-12-23",
      "method": "qr_scan",
      "status": "Checked In"
    }
  ]
}
```

---

## 4. Azure Voice Agent REST APIs

### 4.1 Health Check
`GET /api/web-voice/health/` *(append `?verify_auth=1` to verify live Azure Entra auth)*

**Response (`200 OK`)**
```json
{
  "status": "ok",
  "configured": true,
  "missing_env_vars": [],
  "agent_name": "GPT",
  "agent_version": "4",
  "project_name": "harshil-0161"
}
```

---

### 4.2 Start Voice Session
`POST /api/web-voice/session/start/`

**Request Body (optional JSON)**
```json
{
  "member_id": "AIA-2026-1003",
  "language": "en"
}
```
*(Omit `agent_name` and `agent_version` so the backend automatically uses the latest configured agent.)*

**Response (`201 Created`)**
```json
{
  "status": "success",
  "session_id": "generated-uuid",
  "websocket_url": "wss://<your-domain>/ws/web-voice/generated-uuid/",
  "audio_config": {
    "format": "pcm16",
    "sample_rate": 24000,
    "channels": 1
  }
}
```

---

### 4.3 End Voice Session
`POST /api/web-voice/session/end/`

**Request Body**
```json
{
  "session_id": "generated-uuid"
}
```

**Response (`200 OK`)**
```json
{
  "status": "success",
  "session": {
    "session_id": "generated-uuid",
    "user_id": null,
    "agent_name": "GPT",
    "agent_version": "4",
    "started_at": "2026-12-23T11:30:00+00:00",
    "ended_at": "2026-12-23T11:32:15+00:00",
    "duration": 135.0,
    "status": "completed",
    "detected_language": "en"
  }
}
```

---

### 4.4 List Voice Sessions, Transcripts & AI Extracted Details
- `GET /api/web-voice/sessions/` *(supports `?status=active|completed|failed`, `?member_id=AIA-2026-1003`, `?include_transcript=1`, `?limit=50`)*
- `GET /api/web-voice/session/<session_id>/` *(session metadata + `extractedDetails` + `transcript` array)*
- `GET /api/web-voice/session/<session_id>/transcript/` *(transcript array only)*
- `POST /api/web-voice/session/<session_id>/extract/` *(triggers/refreshes AI extraction on demand and returns `extractedDetails` + `transcript`)*
- `GET /api/web-voice/insights/` *(Admin Dashboard endpoint: returns all sessions with `extractedDetails`, `outcome`, `summary`, `memberId`, and optional `?include_transcript=1`, `?search=`, `?outcome=`, `?member_id=`)*

**`extractedDetails` Object Shape (auto-extracted when session ends):**
```json
{
  "userName": "Rajesh Kapoor",
  "address": "42 Broadway, Hicksville, NY 11801",
  "phone": "516-555-0123",
  "dob": "1958-05-14",
  "email": "rajesh@example.com",
  "emergencyContactName": "Sunita Kapoor",
  "emergencyRelationship": "Spouse",
  "emergencyPhone": "516-555-0199",
  "pcpName": "Dr. Patel",
  "pcpContactInfo": "Northwell Health (516-555-0110)",
  "outcome": "Completed",
  "summary": "Collected full participant, emergency contact, and PCP details.",
  "extractedAt": "2026-12-24T10:35:00+00:00"
}
```

---

## 5. Voice Agent WebSocket Protocol

Connect to the `websocket_url` returned by `POST /api/web-voice/session/start/`:

```text
wss://<your-domain>/ws/web-voice/<session_id>/
```

Wait for `session.ready` before streaming microphone audio.

### 5.1 Frontend → Backend Events

| Event `type` | Payload | Purpose |
|---|---|---|
| `audio.append` | `{"type": "audio.append", "audio": "<base64_pcm16>"}` | Stream live microphone PCM16 (24kHz, mono) audio chunks |
| `playback.clear` (or `response.cancel`) | `{"type": "playback.clear"}` | Manually interrupt/cancel the AI's current response |
| `session.end` | `{"type": "session.end"}` | Gracefully close the WebSocket & mark session completed |

### 5.2 Backend → Frontend Events

| Event `type` | Payload | Purpose |
|---|---|---|
| `session.ready` | `{"type": "session.ready", "session_id": "<uuid>"}` | Azure Voice Live connected; safe to start streaming mic audio |
| `speech.started` | `{"type": "speech.started"}` | Server VAD detected user started speaking |
| `speech.stopped` | `{"type": "speech.stopped"}` | Server VAD detected user stopped speaking |
| `response.started` | `{"type": "response.started"}` | AI started generating a response |
| `audio.delta` | `{"type": "audio.delta", "audio": "<base64_pcm16>"}` | Base64-encoded PCM16 (24kHz, mono) audio chunk to play |
| `transcript` | `{"type": "transcript", "role": "user" \| "assistant", "text": "..."}` | Live transcript turn for UI display |
| `response.completed` | `{"type": "response.completed"}` | AI finished responding |
| `playback.clear` | `{"type": "playback.clear"}` | **Stop and clear** queued browser audio immediately (user interrupted AI) |
| `session.end` | `{"type": "session.end", "session_id": "<uuid>"}` | Session closed |
| `error` | `{"type": "error", "code": "...", "message": "..."}` | Connection or processing error |

---

## 6. Audio Format & Browser Implementation Notes

- **Encoding**: Signed 16-bit little-endian PCM (`pcm16` / `Int16Array`)
- **Sample Rate**: `24000` Hz
- **Channels**: `1` (Mono)
- **Transport**: Base64 string inside JSON (`audio.append` and `audio.delta`)

### Recommended React Audio Flow
1. **Start**: Call `POST /api/web-voice/session/start/`, open `new WebSocket(websocket_url)`, and initialize `AudioContext`.
2. **Mic Capture**: Capture microphone via `AudioWorklet` (or `ScriptProcessorNode`), downsample from the browser's native sample rate (typically `48000` Hz) to `24000` Hz `Int16Array`, Base64-encode, and send `{"type": "audio.append", "audio": ...}` once `session.ready` arrives.
3. **Playback Queue**: Decode each incoming `audio.delta` Base64 string into `Int16Array` → `Float32Array` (`sample / 32768`), create an `AudioBuffer` at `24000` Hz, and schedule playback sequentially using `nextPlayTime = Math.max(audioCtx.currentTime, nextPlayTime)`.
4. **Interruption (`playback.clear`)**: When `playback.clear` is received, immediately call `.stop()` on all queued/active `AudioBufferSourceNode` instances and reset `nextPlayTime = audioCtx.currentTime`.
5. **Mute/Unmute**: Keep the WebSocket open and simply pause sending `audio.append` frames while muted.
6. **Stop**: Send `{"type": "session.end"}`, close the WebSocket, stop mic tracks, and call `POST /api/web-voice/session/end/`.

For a working reference implementation, see `web_voice_bot/templates/web_voice_bot/test_client.html` in the backend repository (accessible at `GET /api/web-voice/test/`).
