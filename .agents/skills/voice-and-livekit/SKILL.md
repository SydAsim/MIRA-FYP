---
name: voice-and-livekit
description: Implement the LiveKit voice worker, provider-neutral VoiceAdapter, strict STT-LLM-TTS cascade, deterministic speech scheduler, client playback exposure tracking, and future SIP telephony readiness.
---

# Voice Pipeline, Speech Policy & LiveKit Skill (`apps/voice_worker`)

Use this skill when building or modifying `apps/voice_worker`, `packages/protocol` voice events, or `packages/speech_policy`.

## 1. Strict Research Cascade vs. Native Audio Adapter
- **Primary Authoritative Path (`STT -> Typed Intent LLM -> Deterministic Speech Scheduler -> TTS`):**
  - Implement this path first (`Phase 4`) so every utterance has exact transcript spans, structured candidate intent JSON, deterministic outcome templates, and frame/word-level playout control.
  - Local/offline default components supported in Compose: `Vosk` (STT), `Qwen2.5` via `llama.cpp` or pinned `Gemini Flash Lite` (typed intent proposal), `eSpeak NG` / `Cartesia` (TTS).
- **Optional Native Audio Adapter (`Gemini Live` / `OpenAI Realtime`):**
  - Implement behind the same `VoiceAdapter` interface (`Phase 9` / demo mode). Even in native-audio mode, suppress free-form consequence claims while a mutation is unresolved and route decisive outcome speech through the deterministic speech scheduler.

---

## 2. Provider-Neutral Normalized Voice Events (`packages/protocol`)
Persist raw provider events alongside these normalized events:
- **User Input & Turns:** `SpeechStarted`, `TranscriptDelta`, `TranscriptFinal`, `PossibleEndOfTurn`, `ConfirmedEndOfTurn`, `SpeechResumed`
- **Interruptions:** `InterruptionCandidate`, `InterruptionAccepted` (classified as `BACKCHANNEL`, `UNRELATED`, `AMBIGUOUS`, `ADDITIVE_INFO`, `CONFLICTING_REVISION`, or `RETRACTION`)
- **Model Proposal:** `ToolProposalReceived` (emits `CandidateIntent` with `workflow_id`, `observed_revision`, `turn_id`, `intent`, `arguments`, `evidence_span` `{utterance_id, audio_start_ms, audio_end_ms, transcript_version}`, `confidence`, `requires_clarification`)
- **Assistant Output & Playout:** `AssistantAudioGenerated`, `AssistantAudioQueued`, `AssistantAudioPlayed`, `AssistantAudioStopped`

---

## 3. Deterministic Outcome Speech Templates (`packages/speech_policy`)
Decisive outcome sentences must never be generated free-form by an LLM. Render strictly from versioned templates bound to a valid `ClaimPermit`:
- **`PROGRESS` (unresolved/checking):** `"I am still checking the appointment. It is not confirmed yet."`
- **`UNKNOWN` (ambiguous provider outcome):** `"I cannot yet determine whether the earlier request completed. I am continuing to check."`
- **`SATISFIED` (verified active appointment):** `"Your {service_type} appointment is confirmed for {local_time} on {local_date} in {iana_timezone}."`
- **`COMPENSATED` (linked cancel + new booking verified):** `"The earlier {old_local_time} booking was cancelled and the {new_local_time} appointment is confirmed."`
- **`ESCALATED` (bounded reconciliation exhausted):** `"I could not safely determine the final booking state. I created a handoff with the unresolved operation details."`

---

## 4. Playback Exposure & Interruption Handling
1. On `SpeechStarted` / `InterruptionAccepted`, immediately halt/pause active TTS playback in LiveKit and record the client's last acknowledged `frame_index` / `word_index` and timestamps (`POST /v1/calls/{id}/playback-events`, deduplicated by idempotent `event_id`).
2. Distinguish non-decisive intro words (e.g., `"Your maintenance..."`) from decisive semantic spans (`status`, `time`, `date`, `timezone`).
3. If a `CONFLICTING_REVISION` or `RETRACTION` is accepted:
   - Cancel any `QUEUED` or unplayed `PUBLISHED` segments whose `ClaimPermit` was invalidated.
   - If a decisive incompatible span was already acknowledged as played, persist a `RepairObligation` in PostgreSQL.
4. Once reconciliation verifies the new revision, issue a new `ClaimPermit` for a corrective withdrawal + current-state template and mark the `RepairObligation` `SATISFIED` only after the corrective segment receives playback completion acknowledgement.

---

## 5. Telephony & Future Pakistani SIM / `091` SIP Readiness
Keep the voice worker agnostic to whether a caller joins via browser WebRTC or a LiveKit SIP participant:
- Read `participant.attributes.get("sip.phoneNumber")` (caller ID) and `participant.attributes.get("sip.trunkPhoneNumber")` (dialed DID) safely with `None` fallbacks for WebRTC sessions.
- Keep LiveKit dispatch rules bound to `agent_name` without hardcoding US phone numbers so a future `091` or `03xx` SIP-GSM trunk drops directly into the same worker.
