"""Voice worker service entry point with LiveKit SIP bridge & Gemini Live integration.

Registers with LiveKit Cloud as agent_name="mira-voice-receptionist" for inbound
US phone calls on +1 484 207 9189.
"""
# ruff: noqa: E402
# dotenv.load_dotenv() MUST run before any other imports so GOOGLE_API_KEY,
# LIVEKIT_*, and GEMINI_LIVE_MODEL are present in the forked child process
# that LiveKit agents spawns for each call.

from __future__ import annotations

import json
import pathlib

import dotenv

_repo_root = pathlib.Path(__file__).resolve().parents[4]
dotenv.load_dotenv(_repo_root / ".env", override=False)

import asyncio
import os
import sys
import threading
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from livekit.agents import (
    AutoSubscribe,
    JobContext,
    WorkerOptions,
    cli,
    function_tool,
)
from livekit.agents.voice import Agent, AgentSession
from observability.logging import get_logger, setup_logging

from voice_worker.adapters.gemini_live import (
    GeminiLiveVoiceAdapter,
    build_mira_greeting,
    build_mira_system_instruction,
)
from voice_worker.live_call import (
    ClaimPlaybackTracker,
    ToolInvocationDeduplicator,
    appointment_target_parameters,
    claim_playback_event_fields,
    inherit_reschedule_parameters,
    poll_until_claim_permit,
    select_active_appointment,
)
from voice_worker.sip import extract_sip_participant_context

logger = get_logger("voice_worker")

API_CONTROLLER_URL = os.getenv("API_CONTROLLER_URL", "http://localhost:8000")
AGENT_NAME = "mira-voice-receptionist"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, Any]:
    setup_logging(log_level=os.getenv("LOG_LEVEL", "INFO"))
    port = int(os.getenv("VOICE_WORKER_PORT", "8001"))
    logger.info("voice_worker_starting", port=port, agent_name=AGENT_NAME)
    yield
    logger.info("voice_worker_stopping")


app = FastAPI(
    title="Commit-Aware Voice Agent - Voice Worker",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
@app.get("/healthz")
async def healthz() -> JSONResponse:
    """Voice worker health check endpoint."""
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "service": "voice_worker",
            "version": "0.1.0",
            "agent_name": AGENT_NAME,
            "voice_adapter": os.getenv("VOICE_ADAPTER", "gemini_live"),
        },
    )


def start_background_health_server(port: int = 8001) -> None:
    """Run lightweight healthz HTTP endpoint in a background daemon thread."""
    import uvicorn

    def _run() -> None:
        uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    logger.info("background_health_server_started", port=port)


async def entrypoint(ctx: JobContext) -> None:
    """Main LiveKit worker entrypoint for inbound SIP and WebRTC calls."""
    logger.info("livekit_job_started", room_name=ctx.room.name)
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)

    participant = await ctx.wait_for_participant()
    logger.info(
        "caller_connected",
        participant_identity=participant.identity,
        attributes=participant.attributes,
    )

    # 1. Extract caller metadata & normalize phone
    sip_ctx = extract_sip_participant_context(participant.identity, participant.attributes)
    caller_phone = sip_ctx.normalized_caller_phone or sip_ctx.raw_caller_phone or "+14842079189"

    # 2. Notify API controller of inbound SIP call
    session_data: dict[str, Any] = {}
    async with httpx.AsyncClient() as http_client:
        try:
            resp = await http_client.post(
                f"{API_CONTROLLER_URL}/v1/telephony/sip-inbound",
                json={
                    "caller_phone": caller_phone,
                    "dialed_trunk": sip_ctx.normalized_dialed_trunk or sip_ctx.dialed_trunk,
                    "livekit_room": ctx.room.name,
                    "default_country": "US",
                },
                timeout=5.0,
            )
        except httpx.HTTPError as exc:
            logger.error("sip_inbound_failed", error=str(exc))
            raise RuntimeError("Unable to create the durable call session.") from exc

        if resp.status_code not in (200, 201):
            logger.error("sip_inbound_registration_rejected", status=resp.status_code)
            raise RuntimeError(
                f"Unable to create the durable call session: HTTP {resp.status_code}."
            )

        try:
            payload = resp.json()
        except ValueError as exc:
            logger.error(
                "sip_inbound_response_invalid_json",
                status=resp.status_code,
                error=str(exc),
            )
            raise RuntimeError("SIP inbound registration returned invalid JSON.") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("SIP inbound registration returned an invalid response shape.")
        session_data = payload

    workflow_id = session_data.get("workflow_id")
    call_session_id = session_data.get("call_session_id")
    if not isinstance(workflow_id, str) or not workflow_id:
        raise RuntimeError("SIP inbound registration omitted the workflow ID.")
    if not isinstance(call_session_id, str) or not call_session_id:
        raise RuntimeError("SIP inbound registration omitted the call session ID.")
    logger.info("sip_inbound_registered", call_session_id=call_session_id, workflow_id=workflow_id)

    voice_adapter_mode = os.getenv("VOICE_ADAPTER", "gemini_live").lower()
    gemini_model_name = os.getenv("GEMINI_LIVE_MODEL", "gemini-3.8-live")
    default_language = os.getenv("MIRA_DEFAULT_LANGUAGE", "ENGLISH").strip().upper()
    supported_languages = {"ENGLISH", "URDU", "ROMAN_URDU", "PASHTO"}
    if default_language not in supported_languages:
        raise ValueError(
            "MIRA_DEFAULT_LANGUAGE must be one of "
            f"{', '.join(sorted(supported_languages))}; received {default_language!r}."
        )
    google_api_key = os.getenv("GOOGLE_API_KEY", "")
    business_name = os.getenv("RECEPTIONIST_BUSINESS_NAME", "MIRA Clinic").strip() or "MIRA Clinic"
    receptionist_persona = os.getenv("RECEPTIONIST_PERSONA", "clinic_receptionist").strip().lower()

    logger.info(
        "voice_config_resolved",
        voice_adapter=voice_adapter_mode,
        gemini_model=gemini_model_name,
        google_api_key_present=bool(google_api_key),
    )

    try:
        if voice_adapter_mode == "gemini_live":
            adapter = GeminiLiveVoiceAdapter(model_name=gemini_model_name)
            active_language = default_language
            current_revision = 0
            current_turn_id = str(uuid4())
            revision_lock = asyncio.Lock()
            session: AgentSession[Any] | None = None
            utterance_tasks: set[asyncio.Task[None]] = set()
            playback_tasks: set[asyncio.Task[None]] = set()
            tool_invocation_deduplicator = ToolInvocationDeduplicator()
            claim_playback_tracker = ClaimPlaybackTracker()

            async def persist_utterance(
                speaker: str,
                transcript: str,
                provider_event_id: str,
            ) -> None:
                try:
                    async with httpx.AsyncClient() as client:
                        response = await client.post(
                            f"{API_CONTROLLER_URL}/v1/calls/{call_session_id}/utterances",
                            json={
                                "speaker": speaker,
                                "transcript": transcript,
                                "provider_event_id": provider_event_id,
                            },
                            timeout=3.0,
                        )
                        if response.status_code != 200:
                            logger.error(
                                "utterance_persistence_rejected",
                                speaker=speaker,
                                status=response.status_code,
                            )
                except httpx.HTTPError as exc:
                    logger.error(
                        "utterance_persistence_failed",
                        speaker=speaker,
                        error=str(exc),
                    )

            def queue_utterance(speaker: str, transcript: str, event_id: str) -> None:
                task = asyncio.create_task(persist_utterance(speaker, transcript, event_id))
                utterance_tasks.add(task)
                task.add_done_callback(utterance_tasks.discard)

            async def persist_playback_event(playback: Any) -> None:
                event_type, played_ms, exposure_unknown = claim_playback_event_fields(playback)
                try:
                    async with httpx.AsyncClient() as client:
                        response = await client.post(
                            f"{API_CONTROLLER_URL}/v1/calls/{call_session_id}/playback-events",
                            json={
                                "audio_segment_id": playback.audio_segment_id,
                                "event_type": event_type,
                                "played_ms": played_ms,
                                "exposure_unknown": exposure_unknown,
                                "event_id": (
                                    f"{call_session_id}:{playback.audio_segment_id}:"
                                    f"{event_type.lower()}"
                                ),
                            },
                            timeout=3.0,
                        )
                        if response.status_code != 200:
                            logger.error(
                                "decisive_playback_event_rejected",
                                status=response.status_code,
                                audio_segment_id=playback.audio_segment_id,
                            )
                except httpx.HTTPError as exc:
                    logger.error(
                        "decisive_playback_event_failed",
                        audio_segment_id=playback.audio_segment_id,
                        error=str(exc),
                    )

            def queue_playback_event(playback: Any) -> None:
                task = asyncio.create_task(persist_playback_event(playback))
                playback_tasks.add(task)
                task.add_done_callback(playback_tasks.discard)

            async def fetch_call_appointments(
                client: httpx.AsyncClient,
            ) -> list[dict[str, Any]] | None:
                try:
                    response = await client.get(
                        f"{API_CONTROLLER_URL}/v1/calls/{call_session_id}/appointments",
                        timeout=3.0,
                    )
                except httpx.HTTPError as exc:
                    logger.error("call_appointments_lookup_failed", error=str(exc))
                    return None
                if response.status_code != 200:
                    logger.error(
                        "call_appointments_lookup_failed",
                        status=response.status_code,
                    )
                    return None
                try:
                    payload = response.json()
                except ValueError as exc:
                    logger.error("call_appointments_response_invalid_json", error=str(exc))
                    return None
                appointments = payload.get("appointments") if isinstance(payload, dict) else None
                if not isinstance(appointments, list) or not all(
                    isinstance(item, dict) for item in appointments
                ):
                    logger.error("call_appointments_response_invalid_shape")
                    return None
                return appointments

            async def fetch_clinic_doctors(client: httpx.AsyncClient) -> list[str]:
                try:
                    response = await client.get(
                        f"{API_CONTROLLER_URL}/v1/dashboard/doctors",
                        timeout=3.0,
                    )
                    response.raise_for_status()
                    payload = response.json()
                except (httpx.HTTPError, ValueError) as exc:
                    logger.error("clinic_doctor_lookup_failed", error=str(exc))
                    return []
                if not isinstance(payload, list):
                    logger.error("clinic_doctor_response_invalid_shape")
                    return []
                doctors = [
                    item["name"]
                    for item in payload
                    if isinstance(item, dict) and isinstance(item.get("name"), str)
                ]
                return doctors

            async def submit_and_resolve(
                tool_name: str,
                arguments: dict[str, Any],
                change_category: str,
                *,
                turn_id: str,
                outcome_context: dict[str, Any] | None = None,
            ) -> str:
                nonlocal current_revision
                if session is None:
                    raise RuntimeError("LiveKit AgentSession is not initialized")

                language = active_language
                async with revision_lock:
                    expected_revision = current_revision
                    proposal = adapter.on_gemini_tool_call(
                        tool_name=tool_name,
                        arguments=arguments,
                        workflow_id=workflow_id,
                        observed_revision=expected_revision,
                        turn_id=turn_id,
                    )
                    try:
                        async with httpx.AsyncClient() as client:
                            response = await client.post(
                                f"{API_CONTROLLER_URL}/v1/workflows/{workflow_id}/revisions",
                                json={
                                    "expected_intent_revision": expected_revision,
                                    "intent_type": proposal.intent,
                                    "parameters": proposal.arguments,
                                    "change_category": change_category,
                                    "speech_language": language,
                                },
                                timeout=3.0,
                            )
                    except httpx.HTTPError as exc:
                        logger.error("live_intent_submission_failed", error=str(exc))
                        return json.dumps(
                            {
                                "status": "VERIFICATION_DELAYED",
                                "instruction": (
                                    "Do not retry or promise a later update. Say once that you "
                                    "cannot confirm the outcome yet."
                                ),
                            }
                        )

                    try:
                        accepted = response.json()
                    except ValueError as exc:
                        logger.error(
                            "live_intent_response_invalid_json",
                            status=response.status_code,
                            error=str(exc),
                        )
                        return (
                            '{"status":"UNKNOWN","instruction":"Do not retry or claim an outcome."}'
                        )
                    if not isinstance(accepted, dict):
                        logger.error("live_intent_response_invalid_shape")
                        return (
                            '{"status":"UNKNOWN","instruction":"Do not retry or claim an outcome."}'
                        )
                    if response.status_code not in (200, 201):
                        logger.warning(
                            "live_intent_rejected",
                            status=response.status_code,
                            response=response.text[:500],
                        )
                        problem_type = str(accepted.get("type", ""))
                        if "appointment-operation-in-progress" in problem_type:
                            return (
                                '{"status":"UNKNOWN",'
                                '"instruction":"Do not retry or claim an outcome."}'
                            )
                        if response.status_code == 409:
                            return json.dumps(
                                {
                                    "status": "NEEDS_CLARIFICATION",
                                    "missing_fields": ["appointment"],
                                }
                            )
                        if response.status_code in (400, 422):
                            return json.dumps(
                                {
                                    "status": "NEEDS_CLARIFICATION",
                                    "missing_fields": ["preferred_date", "preferred_time"],
                                }
                            )
                        return (
                            '{"status":"VERIFICATION_DELAYED",'
                            '"instruction":"Do not retry or promise a later update."}'
                        )
                    if accepted.get("status") == "NEEDS_CLARIFICATION":
                        return json.dumps(
                            {
                                "status": "NEEDS_CLARIFICATION",
                                "missing_fields": accepted.get("missing_fields", ["appointment"]),
                            }
                        )
                    try:
                        accepted_revision = int(accepted["revision_no"])
                    except (KeyError, TypeError, ValueError) as exc:
                        logger.error("accepted_live_intent_revision_invalid", error=str(exc))
                        return (
                            '{"status":"UNKNOWN","instruction":"Do not retry or claim an outcome."}'
                        )
                    current_revision = accepted_revision
                    operation_id = accepted.get("operation_id")

                if not isinstance(operation_id, str) or not operation_id:
                    logger.error("accepted_live_intent_missing_operation")
                    return '{"status":"UNKNOWN","instruction":"Do not retry or claim an outcome."}'

                loop = asyncio.get_running_loop()
                poll_started = loop.time()

                async with httpx.AsyncClient() as poll_client:

                    async def fetch_resolution() -> dict[str, Any]:
                        resolution_response = await poll_client.get(
                            f"{API_CONTROLLER_URL}/v1/operations/{operation_id}/resolution",
                            timeout=0.5,
                        )
                        if resolution_response.status_code != 200:
                            raise RuntimeError(
                                "Operation resolution returned "
                                f"HTTP {resolution_response.status_code}"
                            )
                        payload = resolution_response.json()
                        if not isinstance(payload, dict):
                            raise RuntimeError(
                                "Operation resolution returned a non-object response"
                            )
                        return payload

                    try:
                        poll_result = await poll_until_claim_permit(
                            fetch_resolution,
                            expected_revision=accepted_revision,
                            timeout_seconds=3.5,
                            poll_interval_seconds=0.1,
                        )
                    except (httpx.HTTPError, RuntimeError, ValueError) as exc:
                        logger.error("operation_resolution_poll_failed", error=str(exc))
                        return (
                            '{"status":"VERIFICATION_DELAYED",'
                            '"instruction":"Do not retry or promise a later update."}'
                        )

                logger.info(
                    "operation_claim_resolution",
                    operation_id=operation_id,
                    status=poll_result["status"],
                    duration_ms=round((loop.time() - poll_started) * 1000, 1),
                )
                if poll_result["status"] != "READY":
                    return json.dumps(poll_result)

                resolution = poll_result["resolution"]
                permit = resolution.get("claim_permit")
                if not isinstance(permit, dict) or not permit.get("id"):
                    logger.error("ready_operation_missing_claim_permit", operation_id=operation_id)
                    return '{"status":"UNKNOWN","instruction":"Do not retry or claim an outcome."}'

                final_appointment = outcome_context
                if tool_name == "reschedule_appointment":
                    async with httpx.AsyncClient() as client:
                        current_appointments = await fetch_call_appointments(client)
                    if current_appointments is None:
                        return (
                            '{"status":"VERIFICATION_DELAYED",'
                            '"instruction":"Do not retry or promise a later update."}'
                        )
                    target_id = arguments.get("target_appointment_id")
                    final_appointment = next(
                        (
                            item
                            for item in current_appointments
                            if str(item.get("id")) == str(target_id)
                        ),
                        None,
                    )
                    if final_appointment is None:
                        logger.error(
                            "verified_reschedule_target_not_visible",
                            operation_id=operation_id,
                            target_appointment_id=target_id,
                        )
                        return (
                            '{"status":"UNKNOWN","instruction":"Do not retry or claim an outcome."}'
                        )

                appointment_details: dict[str, Any] = {}
                if final_appointment is not None:
                    try:
                        timezone_name = str(
                            final_appointment.get("iana_timezone") or "Asia/Karachi"
                        )
                        local_start = datetime.fromisoformat(
                            str(final_appointment["slot_start"])
                        ).astimezone(ZoneInfo(timezone_name))
                        appointment_details = {
                            "appointment_id": final_appointment["id"],
                            "provider_booking_id": final_appointment.get("provider_booking_id"),
                            "service_type": final_appointment["service_type"],
                            "date": local_start.date().isoformat(),
                            "time": local_start.strftime("%I:%M %p").lstrip("0"),
                            "iana_timezone": timezone_name,
                            "version": final_appointment.get("lock_version"),
                        }
                    except (KeyError, TypeError, ValueError) as exc:
                        logger.error(
                            "verified_appointment_payload_invalid",
                            operation_id=operation_id,
                            error=str(exc),
                        )
                        return (
                            '{"status":"UNKNOWN","instruction":"Do not retry or claim an outcome."}'
                        )

                try:
                    async with httpx.AsyncClient() as client:
                        publish_response = await client.post(
                            f"{API_CONTROLLER_URL}/v1/calls/{call_session_id}/claim-permits/"
                            f"{permit['id']}/publish",
                            timeout=3.0,
                        )
                except httpx.HTTPError as exc:
                    logger.error(
                        "claim_permit_publication_outcome_unknown",
                        operation_id=operation_id,
                        error=str(exc),
                    )
                    return '{"status":"UNKNOWN","instruction":"Do not retry or claim an outcome."}'
                if publish_response.status_code != 200:
                    logger.warning(
                        "claim_permit_publication_denied",
                        status=publish_response.status_code,
                        operation_id=operation_id,
                    )
                    return '{"status":"UNKNOWN","instruction":"Do not retry or claim an outcome."}'
                try:
                    published = publish_response.json()
                    audio_segment_id = str(published["audio_segment_id"])
                    rendered_text = str(published["rendered_text"])
                    duration_ms = int(published["duration_ms"])
                except (KeyError, TypeError, ValueError) as exc:
                    logger.error(
                        "claim_permit_publication_payload_invalid",
                        operation_id=operation_id,
                        error=str(exc),
                    )
                    return '{"status":"UNKNOWN","instruction":"Do not retry or claim an outcome."}'

                claim_playback_tracker.add(audio_segment_id, rendered_text, duration_ms)
                raw_profile = session_data.get("resident") or session_data.get("resident_profile")
                profile = raw_profile if isinstance(raw_profile, dict) else {}
                result: dict[str, Any] = {
                    "status": "CANCELLED" if tool_name == "cancel_appointment" else "CONFIRMED",
                    "confirmation_text": rendered_text,
                    "claim_permit_id": permit["id"],
                    "full_name": profile.get("name"),
                    "unit": profile.get("unit") or profile.get("unit_number"),
                    "appointment": appointment_details,
                }
                return json.dumps(result, ensure_ascii=False)

            async def submit_and_resolve_once(
                tool_name: str,
                arguments: dict[str, Any],
                change_category: str,
                *,
                turn_id: str,
                outcome_context: dict[str, Any] | None = None,
            ) -> str:
                return await submit_and_resolve(
                    tool_name,
                    arguments,
                    change_category,
                    turn_id=turn_id,
                    outcome_context=outcome_context,
                )

            async def run_mutation_tool(
                tool_name: str,
                arguments: dict[str, Any],
                change_category: str,
                *,
                outcome_context: dict[str, Any] | None = None,
            ) -> str:
                turn_id = current_turn_id
                return await tool_invocation_deduplicator.run(
                    turn_id=turn_id,
                    tool_name=tool_name,
                    parameters={
                        "arguments": arguments,
                        "change_category": change_category,
                    },
                    operation=lambda: submit_and_resolve_once(
                        tool_name,
                        arguments,
                        change_category,
                        turn_id=turn_id,
                        outcome_context=outcome_context,
                    ),
                )

            # Invariant 11: Realtime tool calls propose CandidateIntent through API Controller
            @function_tool
            async def schedule_appointment(
                slot_start: str,
                slot_end: str,
                clinic_doctor: str,
                clinic_intent: str,
            ) -> str:
                """Propose a clinic appointment after collecting the doctor and visit type."""
                profile = session_data.get("resident") or session_data.get("resident_profile") or {}
                patient_name = profile.get("name") if isinstance(profile, dict) else None
                return await run_mutation_tool(
                    "schedule_appointment",
                    {
                        "slot_start": slot_start,
                        "slot_end": slot_end,
                        "category": "OTHER",
                        "clinic_doctor": clinic_doctor,
                        "clinic_intent": clinic_intent,
                        "patient_name": patient_name or "Unknown patient",
                        "call_id": str(call_session_id),
                    },
                    "INITIAL",
                )

            @function_tool
            async def reschedule_appointment(
                slot_start: str | None = None,
                slot_end: str | None = None,
                preferred_date: str | None = None,
                preferred_time: str | None = None,
                target_appointment_id: str | None = None,
                service_type: str | None = None,
            ) -> str:
                """Propose rescheduling an existing appointment to a new time window."""
                async with httpx.AsyncClient() as client:
                    appointments = await fetch_call_appointments(client)
                if appointments is None:
                    return (
                        '{"status":"UNKNOWN","reason":"appointment_lookup_failed",'
                        '"instruction":"Do not retry or claim an outcome."}'
                    )
                if not appointments:
                    return '{"status":"UNAVAILABLE","reason":"no_active_appointment"}'
                appointment = select_active_appointment(
                    appointments,
                    target_appointment_id=target_appointment_id,
                    service_type=service_type,
                )
                if appointment is None:
                    return json.dumps(
                        {
                            "status": "NEEDS_CLARIFICATION",
                            "missing_fields": ["appointment"],
                            "available_services": sorted(
                                {
                                    str(item.get("service_type"))
                                    for item in appointments
                                    if item.get("service_type")
                                }
                            ),
                        }
                    )
                if not (preferred_time or slot_start):
                    return '{"status":"NEEDS_CLARIFICATION","missing_fields":["preferred_time"]}'
                try:
                    parameters = inherit_reschedule_parameters(
                        appointment,
                        preferred_date=preferred_date,
                        preferred_time=preferred_time,
                        slot_start=slot_start,
                    )
                except (KeyError, TypeError, ValueError) as exc:
                    logger.error("reschedule_appointment_context_invalid", error=str(exc))
                    return '{"status":"UNKNOWN","reason":"appointment_data_invalid"}'
                if slot_end:
                    parameters["slot_end"] = slot_end
                return await run_mutation_tool(
                    "reschedule_appointment",
                    parameters,
                    "PARAMETER_CORRECTION",
                    outcome_context=appointment,
                )

            @function_tool
            async def cancel_appointment(
                target_appointment_id: str | None = None,
                service_type: str | None = None,
            ) -> str:
                """Propose cancelling an existing maintenance appointment."""
                async with httpx.AsyncClient() as client:
                    appointments = await fetch_call_appointments(client)
                if appointments is None:
                    return (
                        '{"status":"UNKNOWN","reason":"appointment_lookup_failed",'
                        '"instruction":"Do not retry or claim an outcome."}'
                    )
                if not appointments:
                    return '{"status":"UNAVAILABLE","reason":"no_active_appointment"}'
                appointment = select_active_appointment(
                    appointments,
                    target_appointment_id=target_appointment_id,
                    service_type=service_type,
                )
                if appointment is None:
                    return json.dumps(
                        {
                            "status": "NEEDS_CLARIFICATION",
                            "missing_fields": ["appointment"],
                            "available_services": sorted(
                                {
                                    str(item.get("service_type"))
                                    for item in appointments
                                    if item.get("service_type")
                                }
                            ),
                        }
                    )
                try:
                    parameters = appointment_target_parameters(appointment)
                except (KeyError, TypeError, ValueError) as exc:
                    logger.error("cancel_appointment_context_invalid", error=str(exc))
                    return '{"status":"UNKNOWN","reason":"appointment_data_invalid"}'
                return await run_mutation_tool(
                    "cancel_appointment",
                    parameters,
                    "RETRACTION",
                    outcome_context=appointment,
                )

            @function_tool
            async def list_appointments() -> str:
                """Look up current active appointments belonging to this caller."""
                async with httpx.AsyncClient() as client:
                    appointments = await fetch_call_appointments(client)
                if appointments is None:
                    return '{"status":"LOOKUP_UNAVAILABLE"}'
                session_data["active_appointments"] = appointments
                return json.dumps({"status": "OK", "appointments": appointments})

            # Construct RealtimeModel with Gemini Live — pass api_key explicitly
            # so the forked child process does not depend on env inheritance.
            if not google_api_key:
                raise ValueError(
                    "GOOGLE_API_KEY is required for Gemini Live but was empty. "
                    "Ensure .env is present at the repo root."
                )

            logger.info(
                "creating_realtime_model",
                model=gemini_model_name,
                voice="Puck",
            )
            resident_profile = session_data.get("resident") or session_data.get("resident_profile")
            async with httpx.AsyncClient() as client:
                clinic_doctors = await fetch_clinic_doctors(client)
            system_instruction = build_mira_system_instruction(
                business_name=business_name,
                persona=receptionist_persona,
                resident_profile=resident_profile,
                active_appointments=session_data.get("active_appointments", []),
                clinic_doctors=clinic_doctors,
                is_new=session_data.get("is_new"),
            )
            rt_model = adapter.create_realtime_model(
                language="ps" if active_language == "PASHTO" else None,
                instructions=system_instruction,
            )

            agent = Agent(
                instructions=system_instruction,
                llm=rt_model,
                tools=[
                    schedule_appointment,
                    reschedule_appointment,
                    cancel_appointment,
                    list_appointments,
                ],
            )

            session = AgentSession()
            close_event = asyncio.Event()

            @session.on("close")
            def _on_session_close(_ev: Any) -> None:
                logger.info("agent_session_closed")
                close_event.set()

            @session.on("user_input_transcribed")
            def _on_user_input_transcribed(event: Any) -> None:
                nonlocal active_language, current_turn_id
                if not event.is_final or not event.transcript.strip():
                    return
                active_language = adapter.detect_language(
                    event.transcript,
                    preferred_language=active_language,
                )
                event_id = str(getattr(event, "item_id", "") or uuid4())
                current_turn_id = event_id
                queue_utterance("CALLER", event.transcript, f"caller:{event_id}")

            @session.on("conversation_item_added")
            def _on_conversation_item_added(event: Any) -> None:
                item = getattr(event, "item", None)
                role = getattr(item, "role", "")
                role = getattr(role, "value", role)
                if item is None or str(role).lower() not in {
                    "assistant",
                    "agent",
                }:
                    return
                content = getattr(item, "content", "")
                parts = content if isinstance(content, list) else [content]
                text_parts = [
                    part if isinstance(part, str) else getattr(part, "text", "") for part in parts
                ]
                transcript = " ".join(str(part).strip() for part in text_parts if part).strip()
                if transcript:
                    claim_playback_tracker.note_assistant_text(transcript)
                    event_id = str(getattr(item, "id", "") or uuid4())
                    queue_utterance("ASSISTANT", transcript, f"assistant:{event_id}")

            @session.on("agent_state_changed")
            def _on_agent_state_changed(event: Any) -> None:
                state = getattr(event, "new_state", "")
                state_value = getattr(state, "value", state)
                state_name = str(state_value).lower().rsplit(".", 1)[-1]
                if state_name not in {"speaking", "listening"}:
                    return
                playback = claim_playback_tracker.note_agent_state(state_name)
                if playback is not None:
                    queue_playback_event(playback)

            @session.on("user_state_changed")
            def _on_user_state_changed(event: Any) -> None:
                state = getattr(event, "new_state", "")
                state_value = getattr(state, "value", state)
                if str(state_value).lower().rsplit(".", 1)[-1] == "speaking":
                    claim_playback_tracker.note_user_speaking()

            await session.start(agent, room=ctx.room)

            greeting = build_mira_greeting(
                business_name,
                resident_profile if isinstance(resident_profile, dict) else None,
                language=active_language,
            )
            session.generate_reply(instructions=f"Say exactly: {greeting}")

            # Keep entrypoint alive until the AgentSession closes so sip-disconnect
            # is only sent when the call/session actually terminates.
            await close_event.wait()
            if utterance_tasks:
                await asyncio.gather(*tuple(utterance_tasks))
            if playback_tasks:
                await asyncio.gather(*tuple(playback_tasks))
        else:
            logger.info("running_in_mock_or_cascade_mode", mode=voice_adapter_mode)

    except Exception as e:
        logger.exception("voice_worker_session_error", error=str(e))
        raise
    finally:
        # Invariant 12: Media disconnect notification to API controller
        if call_session_id:
            try:
                async with httpx.AsyncClient() as http_client:
                    await http_client.post(
                        f"{API_CONTROLLER_URL}/v1/telephony/sip-disconnect",
                        json={"call_session_id": call_session_id},
                        timeout=5.0,
                    )
                    logger.info("sip_disconnect_sent", call_session_id=call_session_id)
            except Exception as e:
                logger.warning("sip_disconnect_failed", error=str(e))


if __name__ == "__main__":
    health_port = int(os.getenv("VOICE_WORKER_PORT", "8001"))
    start_background_health_server(port=health_port)

    # Pass default command 'dev' if invoked directly with no subcommands
    args = sys.argv[1:]
    if not args:
        sys.argv.append("dev")

    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            agent_name=AGENT_NAME,
            ws_url=os.getenv("LIVEKIT_URL"),
            api_key=os.getenv("LIVEKIT_API_KEY"),
            api_secret=os.getenv("LIVEKIT_API_SECRET"),
        )
    )
