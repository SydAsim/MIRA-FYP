"""Smoke test: verify Gemini Live API WebSocket connects and returns audio.

This script tests end-to-end without needing a phone call:
1. POST /v1/telephony/sip-inbound to API controller
2. Open a real google-genai Live session with GOOGLE_API_KEY
3. Send a short text turn and confirm audio chunks come back
"""

from __future__ import annotations

import asyncio
import os
import pathlib
import sys

import dotenv

# Load .env from repo root
repo_root = pathlib.Path(__file__).resolve().parents[1]
dotenv.load_dotenv(repo_root / ".env", override=False)

import httpx


async def test_sip_inbound() -> dict:
    """Test POST /v1/telephony/sip-inbound."""
    url = os.getenv("API_CONTROLLER_URL", "http://localhost:8000")
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{url}/v1/telephony/sip-inbound",
            json={
                "caller_phone": "+923131935528",
                "dialed_trunk": "14842079189",
                "livekit_room": "mira-call-smoke-test",
                "default_country": "US",
            },
            timeout=10.0,
        )
        print(f"[SIP Inbound] Status: {resp.status_code}")
        data = resp.json()
        print(f"[SIP Inbound] Response: {data}")
        assert resp.status_code in (200, 201), f"Expected 200/201, got {resp.status_code}"
        return data


async def test_gemini_live_session() -> bool:
    """Open a real Gemini Live WebSocket and confirm audio generation."""
    api_key = os.getenv("GOOGLE_API_KEY")
    model_name = os.getenv("GEMINI_LIVE_MODEL", "gemini-2.5-flash-native-audio-preview-12-2025")

    if not api_key:
        print("[Gemini Live] ERROR: GOOGLE_API_KEY not set")
        return False

    print(f"[Gemini Live] API key present: True (len={len(api_key)})")
    print(f"[Gemini Live] Model: {model_name}")

    # Try the configured model first, then fallback candidates
    models_to_try = [model_name]
    fallbacks = [
        "gemini-2.5-flash-native-audio-preview-12-2025",
        "gemini-2.0-flash-live-001",
        "gemini-2.0-flash-exp",
    ]
    for fb in fallbacks:
        if fb not in models_to_try:
            models_to_try.append(fb)

    from google import genai
    from google.genai import types

    for model in models_to_try:
        print(f"\n[Gemini Live] Trying model: {model}")
        try:
            client = genai.Client(api_key=api_key)
            config = types.LiveConnectConfig(
                response_modalities=["AUDIO"],
            )
            audio_chunks_received = 0
            text_received = ""
        for api_ver in ("v1alpha", "v1beta"):
            print(f"\n[Gemini Live] Trying model: {model} (api_version={api_ver})")
            try:
                client = genai.Client(
                    api_key=api_key, http_options={"api_version": api_ver}
                )
                config = types.LiveConnectConfig(
                    response_modalities=["AUDIO"],
                )
                audio_chunks_received = 0
                text_received = ""

            async with client.aio.live.connect(model=model, config=config) as session:
                print(f"[Gemini Live] WebSocket CONNECTED to {model}")
                async with client.aio.live.connect(model=model, config=config) as session:
                    print(f"[Gemini Live] WebSocket CONNECTED to {model} ({api_ver})")

                # Send a short text message to trigger audio response
                await session.send_client_content(
                    turns=types.Content(
                        role="user",
                        parts=[types.Part(text="Say hello in one short sentence.")],
                    ),
                    turn_complete=True,
                )
                print("[Gemini Live] Sent greeting prompt, waiting for audio response...")
                    # Send a short text message to trigger audio response
                    await session.send_client_content(
                        turns=types.Content(
                            role="user",
                            parts=[types.Part(text="Say hello in one short sentence.")],
                        ),
                        turn_complete=True,
                    )
                    print("[Gemini Live] Sent greeting prompt, waiting for audio response...")

                # Read responses with a timeout
                async def read_responses() -> None:
                    nonlocal audio_chunks_received, text_received
                    async for response in session.receive():
                        if response.server_content:
                            sc = response.server_content
                            if sc.model_turn and sc.model_turn.parts:
                                for part in sc.model_turn.parts:
                                    if part.inline_data:
                                        audio_chunks_received += 1
                                        if audio_chunks_received <= 3:
                                            print(
                                                f"[Gemini Live] Audio chunk #{audio_chunks_received}: "
                                                f"{len(part.inline_data.data)} bytes, "
                                                f"mime={part.inline_data.mime_type}"
                                            )
                                    if part.text:
                                        text_received += part.text
                            if sc.turn_complete:
                                print("[Gemini Live] Turn complete")
                                return
                    # Read responses with a timeout
                    async def read_responses() -> None:
                        nonlocal audio_chunks_received, text_received
                        async for response in session.receive():
                            if response.server_content:
                                sc = response.server_content
                                if sc.model_turn and sc.model_turn.parts:
                                    for part in sc.model_turn.parts:
                                        if part.inline_data:
                                            audio_chunks_received += 1
                                            if audio_chunks_received <= 3:
                                                print(
                                                    f"[Gemini Live] Audio chunk #{audio_chunks_received}: "
                                                    f"{len(part.inline_data.data)} bytes, "
                                                    f"mime={part.inline_data.mime_type}"
                                                )
                                        if part.text:
                                            text_received += part.text
                                if sc.turn_complete:
                                    print("[Gemini Live] Turn complete")
                                    return

                try:
                    await asyncio.wait_for(read_responses(), timeout=15.0)
                except asyncio.TimeoutError:
                    print("[Gemini Live] Timeout after 15s (may still have received some audio)")
                    try:
                        await asyncio.wait_for(read_responses(), timeout=15.0)
                    except asyncio.TimeoutError:
                        print("[Gemini Live] Timeout after 15s (may still have received some audio)")

            print(f"\n[Gemini Live] RESULTS for {model}:")
            print(f"  Audio chunks received: {audio_chunks_received}")
            if text_received:
                print(f"  Text received: {text_received[:200]}")
                print(f"\n[Gemini Live] RESULTS for {model} ({api_ver}):")
                print(f"  Audio chunks received: {audio_chunks_received}")
                if text_received:
                    print(f"  Text received: {text_received[:200]}")

            if audio_chunks_received > 0:
                print(f"\n✅ SUCCESS: {model} returned {audio_chunks_received} audio chunks")
                # Update .env if this wasn't the configured model
                if model != model_name:
                    env_path = repo_root / ".env"
                    content = env_path.read_text()
                    content = content.replace(
                        f"GEMINI_LIVE_MODEL={model_name}",
                        f"GEMINI_LIVE_MODEL={model}",
                if audio_chunks_received > 0:
                    print(
                        f"\n✅ SUCCESS: {model} ({api_ver}) returned {audio_chunks_received} audio chunks"
                    )
                    env_path.write_text(content)
                    print(f"  Updated .env: GEMINI_LIVE_MODEL={model}")
                return True
            else:
                print(f"⚠ No audio chunks from {model}, trying next...")
                    # Update .env if this wasn't the configured model
                    if model != model_name:
                        env_path = repo_root / ".env"
                        content = env_path.read_text()
                        content = content.replace(
                            f"GEMINI_LIVE_MODEL={model_name}",
                            f"GEMINI_LIVE_MODEL={model}",
                        )
                        env_path.write_text(content)
                        print(f"  Updated .env: GEMINI_LIVE_MODEL={model}")
                    return True
                else:
                    print(f"⚠ No audio chunks from {model} ({api_ver}), trying next...")

        except Exception as e:
            print(f"[Gemini Live] FAILED for {model}: {type(e).__name__}: {e}")
            continue
            except Exception as e:
                print(f"[Gemini Live] FAILED for {model} ({api_ver}): {type(e).__name__}: {e}")
                continue

    print("\n❌ ALL models failed to return audio")
    return False


async def main() -> None:
    print("=" * 70)
    print("MIRA Gemini Live Smoke Test")
    print("=" * 70)

    # Test 1: SIP inbound endpoint
    print("\n--- Test 1: SIP Inbound Registration ---")
    try:
        sip_data = await test_sip_inbound()
        print("✅ SIP inbound registration succeeded")
    except Exception as e:
        print(f"❌ SIP inbound failed: {e}")
        sip_data = {}

    # Test 2: Gemini Live audio generation
    print("\n--- Test 2: Gemini Live Audio Generation ---")
    audio_ok = await test_gemini_live_session()

    # Summary
    print("\n" + "=" * 70)
    print("SMOKE TEST SUMMARY")
    print("=" * 70)
    print(f"  SIP Inbound:      {'✅ PASS' if sip_data else '❌ FAIL'}")
    print(f"  Gemini Live Audio: {'✅ PASS' if audio_ok else '❌ FAIL'}")
    print("=" * 70)

    if not audio_ok:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
