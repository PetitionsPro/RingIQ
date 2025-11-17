"""Booking service for booking confirmation and chat orchestration.

Handles idempotent booking transactions, booking queries, and hybrid chat
orchestration that blends LLM interpretation with deterministic workflows.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Optional

import asyncpg  # type: ignore[import-untyped]
from redis.asyncio import Redis  # type: ignore[attr-defined]
from zoneinfo import ZoneInfo

from app.agents.orchestrator import HybridOrchestrator, OrchestratorDecision
from app.config import settings
from app.conversation.stages import (
    ConversationStage,
    ConversationSubStage,
    get_stage,
    get_sub_stage,
    set_sub_stage,
    stage_changed,
)
from app.redis_helpers import acquire_lock, release_lock
from app.repositories.audit_repository import AuditRepository
from app.repositories.booking_repository import BookingRepository
from app.repositories.contractor_repository import ContractorRepository
from app.repositories.hold_repository import HoldRepository
from app.repositories.idempotency_repository import IdempotencyRepository
from app.services.contractor_service import ContractorService
from app.services.hold_service import HoldService
from app.services.intent_service import IntentService
from app.services.session_service import SessionService
from app.workflows.booking_workflow import BookingWorkflow
from app.workflows.validators import (
    validate_booking_inputs,
    validate_hold_inputs,
    validate_quote_inputs,
)


class SessionLockedException(Exception):
    """Raised when the service cannot acquire a session lock."""


@dataclass(slots=True)
class ConversationOutcome:
    """Result of executing a workflow action or conversational fallback."""

    reply_text: str
    next_stage: ConversationStage
    sub_stage: Optional[ConversationSubStage]


class BookingService:
    """Service for booking-related business logic and orchestration."""

    def __init__(
        self,
        booking_repo: BookingRepository,
        hold_repo: HoldRepository,
        contractor_repo: ContractorRepository,
        idempotency_repo: IdempotencyRepository,
        audit_repo: AuditRepository,
        redis: Redis,
        session_service: SessionService,
        intent_service: IntentService,
        contractor_service: ContractorService,
        hold_service: HoldService,
    ) -> None:
        self.booking_repo = booking_repo
        self.hold_repo = hold_repo
        self.contractor_repo = contractor_repo
        self.idempotency_repo = idempotency_repo
        self.audit_repo = audit_repo
        self.redis = redis
        self.session_service = session_service
        self.intent_service = intent_service
        self.contractor_service = contractor_service
        self.hold_service = hold_service
        self.booking_workflow = BookingWorkflow(
            contractor_service=contractor_service,
            hold_service=hold_service,
            confirm_booking_callback=self.confirm_booking,
        )
        self.orchestrator = HybridOrchestrator(intent_service=intent_service)

    async def confirm_booking(
        self,
        idem_key: str,
        user_id: str,
        contractor_id: str,
        specialization_id: str,
        start_ts: datetime,
        end_ts: datetime,
        payload: dict[str, Any],
        trace_id: str,
        session_id: str,
    ) -> dict[str, Any]:
        """Idempotent booking confirmation with transactional guarantees."""

        cached = await self.idempotency_repo.get_cached_response(idem_key)
        if cached:
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="booking_idempotency_hit",
                payload={
                    "idem_key": idem_key,
                    "cached_response": cached["response"],
                },
            )
            return cached["response"]

        try:
            async with self.booking_repo.db.transaction():
                hourly_rate = await self.contractor_repo.get_hourly_rate(
                    contractor_id=contractor_id,
                    specialization_id=specialization_id,
                )
                if hourly_rate is None:
                    raise ValueError(
                        f"No rate found for contractor {contractor_id} "
                        f"and specialization {specialization_id}"
                    )

                duration_hours = (end_ts - start_ts).total_seconds() / 3600
                amount = hourly_rate * duration_hours
                booking_ref = f"BK-{uuid.uuid4().hex[:8].upper()}"

                booking_data = {
                    "booking_ref": booking_ref,
                    "contractor_id": contractor_id,
                    "user_id": user_id,
                    "specialization_id": specialization_id,
                    "payload": payload,
                    "amount": amount,
                    "currency": "USD",
                    "status": "CONFIRMED",
                    "start_ts": start_ts,
                    "end_ts": end_ts,
                }
                booking = await self.booking_repo.create_booking(booking_data)

                # HOLD flow deprecated: no DB hold status updates

                response = {
                    "ok": True,
                    "booking_id": str(booking["id"]),
                    "booking_ref": booking_ref,
                    "error": None,
                }
                await self.idempotency_repo.store_response(idem_key=idem_key, response=response)
                await self.audit_repo.create_audit_log(
                    trace_id=trace_id,
                    session_id=session_id,
                    event_type="booking_confirm_success",
                    payload={
                        "booking_id": str(booking["id"]),
                        "booking_ref": booking_ref,
                        "contractor_id": contractor_id,
                        "user_id": user_id,
                        "amount": amount,
                    },
                )
                return response

        except asyncpg.exceptions.ExclusionViolationError as exc:
            response = {
                "ok": False,
                "booking_id": None,
                "booking_ref": None,
                "error": "booking_conflict",
            }
            await self.idempotency_repo.store_response(idem_key=idem_key, response=response)
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="booking_conflict",
                payload={
                    "contractor_id": contractor_id,
                    "start_ts": start_ts.isoformat(),
                    "end_ts": end_ts.isoformat(),
                    "error": str(exc),
                },
            )
            return response

        except Exception as exc:  # pragma: no cover - defensive logging
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="error",
                payload={
                    "error_type": type(exc).__name__,
                    "message": str(exc),
                    "operation": "booking_confirm",
                },
            )
            raise

    async def query_booking_status(
        self,
        booking_ref: Optional[str],
        user_id: Optional[str],
    ) -> dict[str, Any]:
        """Return booking records filtered by booking reference or user."""

        bookings: list[dict[str, Any]] = []
        if booking_ref:
            booking = await self.booking_repo.find_by_ref(booking_ref)
            if booking:
                bookings.append(booking)
        elif user_id:
            bookings = await self.booking_repo.find_by_user(user_id)

        return {"bookings": bookings}

    async def handle_chat_message(
        self,
        session_id: str,
        transcript: str,
        user_id: Optional[str],
        trace_id: str,
    ) -> dict[str, Any]:
        """Primary orchestration entry point for chat turns."""

        lock_key = f"lock:session:{session_id}"
        lock_owner = str(uuid.uuid4())
        lock_ttl_ms = settings.LOCK_TTL_MS

        lock_acquired = await acquire_lock(
            redis=self.redis,
            lock_key=lock_key,
            owner=lock_owner,
            ttl_ms=lock_ttl_ms,
        )
        if not lock_acquired:
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="session_lock_failed",
                payload={"transcript": transcript},
            )
            raise SessionLockedException("Session is busy")

        try:
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="lock_acquired",
                payload={"lock_key": lock_key},
            )

            session_state = await self.session_service.load_session_state(session_id) or {}
            previous_stage = get_stage(session_state)
            previous_sub_stage = get_sub_stage(session_state)
            
            # Record user message in conversation history
            self.session_service.record_user_message(session_state, transcript)

            decision = await self.orchestrator.decide(
                transcript=transcript,
                session_state=session_state,
                stage=previous_stage,
            )

            session_state = self.session_service.apply_slot_updates(session_state, decision.slots)
            session_state.setdefault("slots", {})
            session_state["last_intent"] = decision.intent_result.intent
            session_state["last_confidence"] = decision.intent_result.confidence

            outcome = await self._execute_decision(
                decision=decision,
                stage=previous_stage,
                sub_stage=previous_sub_stage,
                session_state=session_state,
                session_id=session_id,
                user_id=user_id,
                trace_id=trace_id,
            )

            reply_text = outcome.reply_text or "I'm still working on that. Could you clarify what you need?"
            next_stage = outcome.next_stage or previous_stage
            next_sub_stage = outcome.sub_stage or previous_sub_stage

            stage_transition_logged = False
            if next_stage != previous_stage:
                self.session_service.update_stage(session_state, next_stage, sub_stage=next_sub_stage)
                stage_transition_logged = True
            else:
                if next_sub_stage != previous_sub_stage:
                    set_sub_stage(session_state, next_sub_stage)
                tracking = self.session_service.mark_stage_retry(
                    session_state,
                    next_stage,
                    intent=decision.intent_result.intent,
                )
                if tracking.stuck:
                    disambiguation = self._handle_stuck(
                        session_state=session_state,
                        previous_stage=previous_stage,
                        intent=decision.intent_result.intent,
                    )
                    reply_text = disambiguation.reply_text
                    next_stage = disambiguation.next_stage
                    next_sub_stage = disambiguation.sub_stage
                    self.session_service.update_stage(session_state, next_stage, sub_stage=next_sub_stage)
                    stage_transition_logged = previous_stage != next_stage
                    await self.audit_repo.create_audit_log(
                        trace_id=trace_id,
                        session_id=session_id,
                        event_type="stage_stuck_reset",
                        payload={
                            "intent": decision.intent_result.intent,
                            "from_stage": previous_stage.value,
                            "retries": tracking.retries,
                        },
                    )

            self.session_service.record_prompt(session_state, reply_text)
            await self.session_service.save_session_state(session_id, session_state)

            if stage_transition_logged or stage_changed(previous_stage, next_stage):
                await self.audit_repo.create_audit_log(
                    trace_id=trace_id,
                    session_id=session_id,
                    event_type="stage_transition",
                    payload={
                        "from": previous_stage.value,
                        "to": next_stage.value,
                        "intent": decision.intent_result.intent,
                    },
                )

            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="chat_response",
                payload={
                    "transcript": transcript,
                    "reply_text": reply_text,
                    "stage": next_stage.value,
                    "sub_stage": next_sub_stage.value if next_sub_stage else None,
                    "intent": decision.intent_result.intent,
                    "action": decision.action,
                    "knowledge_snippets": decision.knowledge_snippets,
                },
            )

            return {"reply_text": reply_text}

        finally:
            lock_released = await release_lock(
                redis=self.redis,
                lock_key=lock_key,
                owner=lock_owner,
            )
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="lock_released",
                payload={"lock_key": lock_key, "released": lock_released},
            )

    async def _execute_decision(
        self,
        *,
        decision: OrchestratorDecision,
        stage: ConversationStage,
        sub_stage: Optional[ConversationSubStage],
        session_state: dict[str, Any],
        session_id: str,
        user_id: Optional[str],
        trace_id: str,
    ) -> ConversationOutcome:
        if decision.action is None:
            reply = decision.reply_text or self._greeting_prefix(session_state)
            return ConversationOutcome(reply, stage, sub_stage)

        if decision.action == "greeting":
            reply = self._handle_greeting(session_state)
            return ConversationOutcome(reply, ConversationStage.DISCOVERY, ConversationSubStage.COLLECTING_SLOTS)

        if decision.action == "reset":
            message = self._reset_session_state(session_state)
            return ConversationOutcome(message, ConversationStage.DISCOVERY, ConversationSubStage.COLLECTING_SLOTS)

        if decision.action == "status":
            reply = await self._handle_status(decision, session_state, user_id)
            return ConversationOutcome(reply, stage, sub_stage)

        if decision.action == "collect_slots":
            target = decision.target_intent or decision.intent_result.intent
            missing = self.intent_service.missing_slots_for_intent(target, session_state)
            question = self.intent_service.generate_clarifying_question(missing)
            if not question:
                question = "Could you share a few more details so I can keep going?"
            # We're asking for more info; clear any previous suggestion
            self._set_suggested_action(session_state, None)
            return ConversationOutcome(question, ConversationStage.DISCOVERY, ConversationSubStage.COLLECTING_SLOTS)

        if decision.action == "quote":
            return await self._handle_quote(
                decision=decision,
                session_state=session_state,
                stage=stage,
                session_id=session_id,
                user_id=user_id,
                trace_id=trace_id,
            )

        if decision.action == "hold":
            return await self._handle_hold(
                decision=decision,
                session_state=session_state,
                session_id=session_id,
                user_id=user_id,
                trace_id=trace_id,
            )

        if decision.action == "confirm":
            return await self._handle_confirm(
                decision=decision,
                session_state=session_state,
                session_id=session_id,
                user_id=user_id,
                trace_id=trace_id,
            )

        reply = decision.reply_text or "Let's circle back to the service and area you need so I can help."
        return ConversationOutcome(reply, ConversationStage.DISCOVERY, ConversationSubStage.COLLECTING_SLOTS)

    async def _handle_quote(
        self,
        *,
        decision: OrchestratorDecision,
        session_state: dict[str, Any],
        stage: ConversationStage,
        session_id: str,
        user_id: Optional[str],
        trace_id: str,
    ) -> ConversationOutcome:
        quote_inputs, missing = validate_quote_inputs(session_state)
        if missing:
            question = self.intent_service.generate_clarifying_question(missing)
            prompt = question or "I need the service type and area before I can grab a quote."
            return ConversationOutcome(prompt, ConversationStage.DISCOVERY, ConversationSubStage.COLLECTING_SLOTS)

        result = await self.booking_workflow.generate_quote(
            specialization_id=quote_inputs["specialization_id"],
            area=quote_inputs["area"],
            quantity=quote_inputs["quantity"],
            unit=quote_inputs["unit"],
            contractor_id=quote_inputs.get("contractor_id"),
            session_id=session_id,
            trace_id=trace_id,
        )

        slots = session_state.setdefault("slots", {})
        session_state.setdefault("providers", result.providers)
        session_state["providers"] = result.providers
        if result.contractor_id:
            slots["contractor_id"] = result.contractor_id
        if result.quote:
            session_state.setdefault("quotes", {})
            session_state["quotes"]["latest"] = result.quote

        if not result.providers:
            message = (
                "I couldn't find anyone available right now. "
                "Want to try a different area or service?"
            )
            self._set_suggested_action(session_state, None)
            return ConversationOutcome(message, ConversationStage.DISCOVERY, ConversationSubStage.COLLECTING_SLOTS)

        # Avoid adding greeting on quote responses; keep the reply concise
        reply = decision.reply_text or result.message
        # After presenting a quote, the next logical action is to proceed to booking confirmation
        self._set_suggested_action(session_state, "confirm")
        return ConversationOutcome(reply, ConversationStage.QUOTE, ConversationSubStage.QUOTE_PRESENTED)

    async def _handle_hold(
        self,
        *,
        decision: OrchestratorDecision,
        session_state: dict[str, Any],
        session_id: str,
        user_id: Optional[str],
        trace_id: str,
    ) -> ConversationOutcome:
        hold_inputs, missing = validate_hold_inputs(session_state)
        if missing:
            question = self.intent_service.generate_clarifying_question(missing)
            prompt = question or "Which contractor should I hold for you?"
            # Continue to expect a hold after we collect missing info
            self._set_suggested_action(session_state, "hold")
            return ConversationOutcome(prompt, ConversationStage.HOLD, ConversationSubStage.HOLD_PENDING)

        slots = session_state.setdefault("slots", {})
        payload = {
            "slots": slots,
            "quote": session_state.get("quotes", {}).get("latest"),
        }

        result = await self.booking_workflow.create_hold(
            contractor_id=hold_inputs["contractor_id"],
            user_id=user_id or "anonymous_user",
            ttl_secs=settings.HOLD_TTL_SECS,
            payload=payload,
            session_id=session_id,
            trace_id=trace_id,
        )

        if result.ok and result.hold_token:
            slots["hold_token"] = result.hold_token
            slots["hold_expires_at"] = result.expires_at
            reply = decision.reply_text or result.message
            # After a successful hold, suggest confirmation next
            self._set_suggested_action(session_state, "confirm")
            return ConversationOutcome(reply, ConversationStage.HOLD, ConversationSubStage.HOLD_PLACED)

        reply = decision.reply_text or result.message
        # Hold not successful, keep suggesting hold flow
        self._set_suggested_action(session_state, "hold")
        return ConversationOutcome(reply, ConversationStage.HOLD, ConversationSubStage.HOLD_PENDING)

    async def _handle_confirm(
        self,
        *,
        decision: OrchestratorDecision,
        session_state: dict[str, Any],
        session_id: str,
        user_id: Optional[str],
        trace_id: str,
    ) -> ConversationOutcome:
        booking_inputs, missing = validate_booking_inputs(session_state)
        if missing:
            question = self.intent_service.generate_clarifying_question(missing)
            prompt = question or "I need the start time before I can book."
            return ConversationOutcome(prompt, ConversationStage.BOOKING, ConversationSubStage.CONFIRMATION_PENDING)

        start_iso = booking_inputs["start_iso"]
        try:
            start_ts = datetime.fromisoformat(start_iso) if start_iso else None
        except ValueError:
            return ConversationOutcome(
                "I couldn't interpret that time. Could you restate the date and time?",
                ConversationStage.BOOKING,
                ConversationSubStage.CONFIRMATION_PENDING,
            )

        if start_ts is None:
            return ConversationOutcome(
                "What day and time should I schedule the work?",
                ConversationStage.BOOKING,
                ConversationSubStage.CONFIRMATION_PENDING,
            )

        # Before actually confirming, present a concise summary and ask for explicit approval
        confirm_meta = session_state.setdefault("_confirm", {})
        awaiting = bool(confirm_meta.get("awaiting_user_confirmation"))

        quantity = booking_inputs["quantity"]
        end_ts = start_ts + timedelta(hours=quantity)
        end_iso = end_ts.isoformat()

        # If we haven't presented the summary yet, do so now and wait for the user's confirmation
        if not awaiting:
            slots = session_state.get("slots", {})
            specialization_id = booking_inputs["specialization_id"] or slots.get("specialization_id")
            # Humanize specialization id
            specialization_label = (
                specialization_id.replace("-", " ").title() if isinstance(specialization_id, str) else "the selected service"
            )
            area = slots.get("area") or "the chosen area"
            contractor_id = booking_inputs["contractor_id"] or slots.get("contractor_id")

            # Try to find contractor name from previously found providers
            contractor_name = None
            providers = session_state.get("providers") or []
            if isinstance(providers, list) and contractor_id:
                for p in providers:
                    if str(p.get("contractor_id")) == str(contractor_id):
                        contractor_name = p.get("name") or p.get("company_name")
                        break

            # Try to include the latest quote amount if present
            amount_text = None
            quote = (session_state.get("quotes") or {}).get("latest") or {}
            amt = quote.get("amount")
            currency = quote.get("currency") or "USD"
            if isinstance(amt, (int, float)):
                amount_text = f"approximately ${amt:,.2f} {currency}"

            # Friendly time string in local US timezone inferred from area/provider
            tz_key = self._resolve_us_timezone(session_state)
            try:
                local_dt = start_ts.astimezone(ZoneInfo(tz_key))
            except Exception:
                local_dt = start_ts
            when_text = local_dt.strftime("%b %d at %I:%M %p")

            parts = [
                f"Please confirm: {specialization_label}",
                f"in {area}",
            ]
            if contractor_name:
                parts.append(f"with {contractor_name}")
            parts.append(f"starting {when_text}")
            if amount_text:
                parts.append(f"for {amount_text}")
            summary = ", ".join(parts) + ". Shall I confirm the booking?"

            # Mark that we've presented the summary and stash computed times
            confirm_meta["awaiting_user_confirmation"] = True
            confirm_meta["start_iso"] = start_iso
            confirm_meta["end_iso"] = end_iso
            # We're explicitly asking for confirmation
            self._set_suggested_action(session_state, "confirm")

            return ConversationOutcome(summary, ConversationStage.BOOKING, ConversationSubStage.CONFIRMATION_PENDING)

        # If we are awaiting confirmation, only proceed when the user's intent is confirmation
        if decision.intent_result.intent != "confirmation":
            return ConversationOutcome(
                "If everything looks good, say 'confirm'. Or tell me what you'd like to change.",
                ConversationStage.BOOKING,
                ConversationSubStage.CONFIRMATION_PENDING,
            )

        payload = {
            "slots": session_state.get("slots", {}),
            "hold_token": booking_inputs.get("hold_token"),
            "idem_key": booking_inputs.get("hold_token") or start_iso,
        }

        result = await self.booking_workflow.confirm_booking(
            contractor_id=booking_inputs["contractor_id"],
            specialization_id=booking_inputs["specialization_id"],
            start_iso=confirm_meta.get("start_iso") or start_iso,
            end_iso=confirm_meta.get("end_iso") or end_iso,
            payload=payload,
            user_id=user_id or "anonymous_user",
            session_id=session_id,
            trace_id=trace_id,
        )

        slots = session_state.setdefault("slots", {})
        if result.ok:
            # Clear confirmation meta after successful booking
            session_state.pop("_confirm", None)
            self._set_suggested_action(session_state, None)
            slots["booking_ref"] = result.booking_ref
            slots["booking_id"] = result.booking_id
            reply = decision.reply_text or result.message
            return ConversationOutcome(reply, ConversationStage.COMPLETE, ConversationSubStage.BOOKING_CONFIRMED)

        reply = decision.reply_text or result.message or "I hit a conflict while confirming that booking."
        return ConversationOutcome(reply, ConversationStage.BOOKING, ConversationSubStage.CONFIRMATION_PENDING)

    async def _handle_status(
        self,
        decision: OrchestratorDecision,
        session_state: dict[str, Any],
        user_id: Optional[str],
    ) -> str:
        slots = session_state.get("slots", {})
        booking_ref = decision.slots.get("booking_ref") or slots.get("booking_ref")
        status = await self.query_booking_status(booking_ref=booking_ref, user_id=user_id)
        return self._format_status_reply(status)

    def _handle_stuck(
        self,
        *,
        session_state: dict[str, Any],
        previous_stage: ConversationStage,
        intent: Optional[str],
    ) -> ConversationOutcome:
        summary = self._summarize_slots(session_state.get("slots", {}))
        
        # Use natural, human-like language instead of exposing technical details
        if summary:
            message = (
                f"Let me make sure I have this right. You mentioned {summary}. "
                "To help you find the right contractor, what service do you need and where are you located?"
            )
        else:
            message = (
                "I want to make sure I understand correctly. "
                "What type of service are you looking for, and what area are you in?"
            )
        
        self._reset_session_state(session_state)
        return ConversationOutcome(message, ConversationStage.DISCOVERY, ConversationSubStage.COLLECTING_SLOTS)

    @staticmethod
    def _summarize_slots(slots: dict[str, Any]) -> str:
        if not slots:
            return ""

        specialization = slots.get("specialization_id") or slots.get("specialization")
        area = slots.get("area")
        contractor = slots.get("contractor_id")
        pieces = []
        if specialization:
            pieces.append(f"service: {specialization}")
        if area:
            pieces.append(f"area: {area}")
        if contractor:
            pieces.append(f"contractor: {contractor}")
        if slots.get("scheduled_start_iso"):
            pieces.append(f"start: {slots['scheduled_start_iso']}")
        return ", ".join(pieces)

    @staticmethod
    def _format_status_reply(status: dict[str, Any]) -> str:
        bookings = status.get("bookings") or []
        if not bookings:
            return "I don't see any bookings on file yet."

        latest = bookings[0]
        ref = latest.get("booking_ref") or latest.get("booking_id")
        start = latest.get("start_ts") or latest.get("start")
        contractor = latest.get("contractor_id")
        parts = ["Here's what I found:"]
        if ref:
            parts.append(f"reference {ref}")
        if contractor:
            parts.append(f"contractor {contractor}")
        if start:
            parts.append(f"starting {start}")
        return ", ".join(parts) + "."

    @staticmethod
    def _handle_greeting(session_state: dict[str, Any]) -> str:
        """Handle greeting intent with a welcoming message.
        
        Args:
            session_state: Current session state
            
        Returns:
            Greeting message string
        """
        meta = session_state.setdefault("_stage_meta", {})
        
        # Check if this is a returning user (has conversation history)
        conversation_history = session_state.get("_conversation_history", [])
        has_history = len(conversation_history) > 2  # More than just this greeting
        
        if has_history:
            # Returning user - shorter greeting
            return "Hello again! How can I help you today?"
        else:
            # New user - full introduction
            meta["greeted"] = True
            return (
                "Hi there! I'm your VoiceAI scheduling assistant. "
                "I can help you find and book contractors for services like plumbing, electrical work, "
                "remodeling, and more. What service do you need?"
            )

    @staticmethod
    def _greeting_prefix(session_state: dict[str, Any]) -> str:
        meta = session_state.setdefault("_stage_meta", {})
        if not meta.get("greeted"):
            meta["greeted"] = True
            return "Hi there! I'm your VoiceAI scheduling assistant. "
        return ""

    def _reset_session_state(self, session_state: dict[str, Any]) -> str:
        session_state.pop("providers", None)
        session_state.pop("quotes", None)
        session_state["slots"] = {}
        self._set_suggested_action(session_state, None)
        return "No problem! Let's start fresh. What service can I help you find?"

    @staticmethod
    def _set_suggested_action(session_state: dict[str, Any], action: Optional[str]) -> None:
        meta = session_state.setdefault("_stage_meta", {})
        if action:
            meta["last_suggested_action"] = action
        else:
            meta.pop("last_suggested_action", None)

    @staticmethod
    def _resolve_us_timezone(session_state: dict[str, Any]) -> str:
        """Resolve a US timezone for display based on the area or provider location."""
        default_tz = "America/New_York"
        city_map = {
            "austin": "America/Chicago",
            "san antonio": "America/Chicago",
            "boston": "America/New_York",
            "new york": "America/New_York",
            "miami": "America/New_York",
            "chicago": "America/Chicago",
            "denver": "America/Denver",
            "phoenix": "America/Phoenix",
            "seattle": "America/Los_Angeles",
            "los angeles": "America/Los_Angeles",
        }
        slots = session_state.get("slots", {}) or {}
        area = slots.get("area")
        if isinstance(area, str):
            key = area.strip().lower()
            if key in city_map:
                return city_map[key]
        # Try providers list
        providers = session_state.get("providers") or []
        contractor_id = slots.get("contractor_id")
        if isinstance(providers, list) and contractor_id:
            for p in providers:
                if str(p.get("contractor_id")) == str(contractor_id):
                    loc = p.get("area") or p.get("location")
                    if isinstance(loc, str):
                        key = loc.strip().lower()
                        if key in city_map:
                            return city_map[key]
                    break
        return default_tz
