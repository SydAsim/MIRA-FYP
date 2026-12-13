# MIRA Telephony Infrastructure: US Local Numbers & Pakistani SIP Bridge

This directory contains configuration templates and CLI setup instructions for bridging public telephone networks (PSTN) into the **Commit-Aware Voice Agent (`MIRA`)** via LiveKit SIP.

---

## 1. LiveKit Native US Local Phone Numbers (No External Trunk Required)

LiveKit Cloud provides built-in phone numbers for testing and production without requiring Twilio or third-party carrier accounts.

### Step-by-Step Setup:
1. **Install and authenticate LiveKit CLI:**
   ```bash
   lk auth
   ```

2. **List and purchase/acquire a free US local number:**
   ```bash
   # List available numbers
   lk number list

   # Acquire a US local phone number (e.g. +14155551234)
   lk number create --country US
   ```

3. **Deploy the Dispatch Rule:**
   ```bash
   lk sip dispatch create infra/sip/livekit-dispatch-rule.json
   ```

4. **Verify Inbound Calling:**
   - Call the provisioned US phone number from any mobile or landline.
   - LiveKit SIP forwards the participant into the room with `sip.phoneNumber` and `sip.trunkPhoneNumber`.
   - The MIRA voice worker resolves or creates the caller profile and begins the voice cascade or Gemini Live session.

---

## 2. Pakistani Local Numbers (`091` Peshawar & `03xx` Mobile GSM Relay)

For residential maintenance deployments in Peshawar / Khyber Pakhtunkhwa (`Asia/Karachi` time zone), PSTN calls from landlines (`091`) and mobile networks (`0300`, `0333`, `0345`, `0312`, `0321`) can be bridged using an on-premises Asterisk PBX or a SIP-GSM gateway.

### Architecture:
```text
[Caller: 091-527-1234 or 0300-1234567]
                 │
                 ▼
  [Local PSTN / SIM Gateway]
                 │ (SIP / UDP)
                 ▼
      [Asterisk 20+ PBX]
        - E.164 Normalization (+92...)
        - TLS / SRTP Encapsulation
                 │ (SIP / TLS)
                 ▼
     [LiveKit SIP Inbound Trunk]
                 │ (WebRTC Data/Audio)
                 ▼
   [MIRA Voice Worker on Port 8001]
```

### Asterisk Configuration:
1. Copy `infra/sip/pjsip.conf` to `/etc/asterisk/pjsip.conf`.
2. Copy `infra/sip/extensions.conf` to `/etc/asterisk/extensions.conf`.
3. Set your LiveKit SIP trunk credentials:
   ```bash
   export LIVEKIT_SIP_TRUNK_PASSWORD="your-secure-livekit-sip-password"
   ```
4. Reload Asterisk:
   ```bash
   asterisk -rx "module reload res_pjsip.so"
   asterisk -rx "dialplan reload"
   ```

---

## 3. Invariants Enforced Across Telephony Calls

- **Invariant 6 (ClaimPermit Gated Speech):** Model speech cannot state decisive confirmations until a single-use ClaimPermit backed by a PostgreSQL verification receipt is issued.
- **Invariant 11 (Model Proposes; Deterministic Code Authorizes):** Real-time tool calls emit `CandidateIntent` proposals evaluated by PostgreSQL transactions.
- **Invariant 12 (Closing Media Does Not Close Durable Work):** When a caller hangs up the telephone call, `call_sessions.status` transitions to `DISCONNECTED`, while durable reconciliation, verification, and repair obligations remain active and asynchronous.

## 4. Pashto Phone-Call Test

The voice worker supports Pashto through Gemini 3.8 Live (`GEMINI_LIVE_MODEL=gemini-3.8-live`).
For a local test call, set `MIRA_DEFAULT_LANGUAGE=PASHTO` in the workspace `.env`, ensure the
voice worker, API, durable worker, both PostgreSQL services, and provider simulator are running,
then restart the voice worker and call the existing LiveKit inbound number. The opening greeting
and permit-backed booking outcomes will use Pashto. Set the value back to `ENGLISH` after testing.

The default language is a test/operator preference; callers can still switch languages during a
call. Pashto transcript detection uses Pashto-specific script characters and Roman Pashto
keywords, so short or ambiguous utterances may need the configured Pashto default.
