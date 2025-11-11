"""Booking service for booking confirmation and chat orchestration.

Handles idempotent booking transactions, booking queries, and main chat
message orchestration with session locking.
"""

import uuid
from datetime import datetime, timedelta
from typing import Any
from redis.asyncio import Redis
import asyncpg

from app.repositories.booking_repository import BookingRepository
from app.repositories.hold_repository import HoldRepository
from app.repositories.contractor_repository import ContractorRepository
from app.repositories.idempotency_repository import IdempotencyRepository
from app.repositories.audit_repository import AuditRepository
from app.redis_helpers import acquire_lock, release_lock
from app.config import settings
from app.services.session_service import SessionService
from app.services.intent_service import IntentService, IntentResult
from app.services.contractor_service import ContractorService
from app.services.hold_service import HoldService
from app.workflows.booking_workflow import BookingWorkflow
from app.conversation.stages import (
    ConversationStage,
    get_stage,
    set_stage,
    stage_changed,
)


class SessionLockedException(Exception):
    """Exception raised when session lock cannot be acquired."""
    pass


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
    ):
        """Initialize service with dependencies.
        
        Args:
            booking_repo: Repository for booking database operations
            hold_repo: Repository for hold database operations
            contractor_repo: Repository for contractor database operations
            idempotency_repo: Repository for idempotency operations
            audit_repo: Repository for audit logging
            redis: Redis client for distributed locking
            session_service: Service for session persistence
            intent_service: Intent detection service
            contractor_service: Contractor domain service for workflows
            hold_service: Hold domain service for workflows
        """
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
        session_id: str
    ) -> dict[str, Any]:
        """Idempotent booking confirmation with transaction.
        
        Checks idempotency cache, then executes transaction to:
        - Get hourly rate
        - Insert booking record
        - Update hold status to CONFIRMED
        - Store idempotency record
        
        Catches exclusion constraint violations and returns conflict error.
        
        Args:
            idem_key: Unique idempotency key
            user_id: User UUID
            contractor_id: Contractor UUID
            specialization_id: Specialization ID
            start_ts: Booking start timestamp
            end_ts: Booking end timestamp
            payload: Additional booking data
            trace_id: Unique trace identifier for request
            session_id: Session identifier
            
        Returns:
            Dictionary with 'ok', 'booking_id', 'booking_ref', 'error'
            
        Requirements: 5.2, 5.3, 5.4, 5.5, 6.2, 6.3, 6.4, 8.1, 8.2, 10.1, 10.2
        """
        # Check idempotency cache
        cached = await self.idempotency_repo.get_cached_response(idem_key)
        if cached:
            # Write audit log for idempotency hit
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="booking_idempotency_hit",
                payload={
                    "idem_key": idem_key,
                    "cached_response": cached["response"]
                }
            )
            
            return cached["response"]
        
        try:
            # Begin transaction
            async with self.booking_repo.db.transaction():
                # Get hourly rate
                hourly_rate = await self.contractor_repo.get_hourly_rate(
                    contractor_id=contractor_id,
                    specialization_id=specialization_id
                )
                
                if hourly_rate is None:
                    raise ValueError(
                        f"No rate found for contractor {contractor_id} "
                        f"and specialization {specialization_id}"
                    )
                
                # Calculate amount (assuming hours between start and end)
                duration_hours = (end_ts - start_ts).total_seconds() / 3600
                amount = hourly_rate * duration_hours
                
                # Generate booking reference
                booking_ref = f"BK-{uuid.uuid4().hex[:8].upper()}"
                
                # Insert booking record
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
                    "end_ts": end_ts
                }
                
                booking = await self.booking_repo.create_booking(booking_data)
                
                # Update hold status if hold_token in payload
                hold_token = payload.get("hold_token")
                if hold_token:
                    await self.hold_repo.update_status(
                        hold_token=hold_token,
                        status="CONFIRMED"
                    )
                
                # Prepare response
                response = {
                    "ok": True,
                    "booking_id": str(booking["id"]),
                    "booking_ref": booking_ref,
                    "error": None
                }
                
                # Store idempotency record
                await self.idempotency_repo.store_response(
                    idem_key=idem_key,
                    response=response
                )
                
                # Write audit log for successful booking
                await self.audit_repo.create_audit_log(
                    trace_id=trace_id,
                    session_id=session_id,
                    event_type="booking_confirm_success",
                    payload={
                        "booking_id": str(booking["id"]),
                        "booking_ref": booking_ref,
                        "contractor_id": contractor_id,
                        "user_id": user_id,
                        "amount": amount
                    }
                )
                
                return response
        
        except asyncpg.exceptions.ExclusionViolationError as e:
            # Exclusion constraint violation - overlapping booking
            response = {
                "ok": False,
                "booking_id": None,
                "booking_ref": None,
                "error": "booking_conflict"
            }
            
            # Store idempotency record for conflict
            await self.idempotency_repo.store_response(
                idem_key=idem_key,
                response=response
            )
            
            # Write audit log for conflict
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="booking_conflict",
                payload={
                    "contractor_id": contractor_id,
                    "start_ts": start_ts.isoformat(),
                    "end_ts": end_ts.isoformat(),
                    "error": str(e)
                }
            )
            
            return response
        
        except Exception as e:
            # Write audit log for error
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="error",
                payload={
                    "error_type": type(e).__name__,
                    "message": str(e),
                    "operation": "booking_confirm"
                }
            )
            
            raise
    
    async def query_booking_status(
        self,
        booking_ref: str | None,
        user_id: str | None
    ) -> dict[str, Any]:
        """Query booking status.
        
        Args:
            booking_ref: Optional booking reference to query specific booking
            user_id: Optional user ID to query all user bookings
            
        Returns:
            Dictionary with 'bookings' list
            
        Requirements: 5.4, 14.3
        """
        bookings = []
        
        if booking_ref:
            booking = await self.booking_repo.find_by_ref(booking_ref)
            if booking:
                bookings.append(booking)
        elif user_id:
            bookings = await self.booking_repo.find_by_user(user_id)
        
        return {
            "bookings": bookings
        }
    
    async def handle_chat_message(
        self,
        session_id: str,
        transcript: str,
        user_id: str | None,
        trace_id: str,
    ) -> dict[str, Any]:
        """Main orchestration for deterministic workflow conversation.
        
        Enforces the staged workflow by evaluating intents, updating slots,
        running workflow steps, and persisting session state while holding the
        session lock.
        """
        lock_key = f"lock:session:{session_id}"
        lock_owner = str(uuid.uuid4())
        lock_ttl_ms = settings.LOCK_TTL_MS
        
        # Acquire session lock
        lock_acquired = await acquire_lock(
            redis=self.redis,
            lock_key=lock_key,
            owner=lock_owner,
            ttl_ms=lock_ttl_ms
        )
        
        if not lock_acquired:
            # Write audit log for lock failure
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="session_lock_failed",
                payload={
                    "transcript": transcript
                }
            )
            
            raise SessionLockedException("Session is busy")
        
        try:
            # Write audit log for lock acquired
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="lock_acquired",
                payload={
                    "lock_key": lock_key
                }
            )

            session_state = await self.session_service.load_session_state(session_id) or {}
            previous_stage = get_stage(session_state)

            intent_result = await self.intent_service.detect_intent_and_slots(
                transcript=transcript,
                session_state=session_state,
            )

            session_state = self.session_service.apply_slot_updates(
                session_state,
                intent_result.slots,
            )
            session_state.setdefault("slots", {})
            session_state["last_intent"] = intent_result.intent
            session_state["last_confidence"] = intent_result.confidence

            reply_text, next_stage = await self._advance_conversation(
                stage=previous_stage,
                intent_result=intent_result,
                session_state=session_state,
                session_id=session_id,
                user_id=user_id,
                trace_id=trace_id,
            )

            if not reply_text:
                reply_text = "I'm still figuring that out. Could you clarify what you need?"

            if next_stage is None:
                next_stage = previous_stage

            transitioned = stage_changed(previous_stage, next_stage)
            set_stage(session_state, next_stage)

            await self.session_service.save_session_state(session_id, session_state)

            if transitioned:
                await self.audit_repo.create_audit_log(
                    trace_id=trace_id,
                    session_id=session_id,
                    event_type="stage_transition",
                    payload={
                        "from": previous_stage.value,
                        "to": next_stage.value,
                        "intent": intent_result.intent,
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
                    "intent": intent_result.intent,
                },
            )

            return {"reply_text": reply_text}
        
        finally:
            # Release lock in finally block to ensure cleanup
            lock_released = await release_lock(
                redis=self.redis,
                lock_key=lock_key,
                owner=lock_owner
            )
            
            # Write audit log for lock released
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="lock_released",
                payload={
                    "lock_key": lock_key,
                    "released": lock_released
                }
            )

    async def _advance_conversation(
        self,
        *,
        stage: ConversationStage,
        intent_result: IntentResult,
        session_state: dict[str, Any],
        session_id: str,
        user_id: str | None,
        trace_id: str,
    ) -> tuple[str, ConversationStage]:
        """Route conversation handling based on current stage and intent."""

        if intent_result.intent == "cancellation":
            message = self._reset_session_state(session_state)
            return message, ConversationStage.INTENT_IDENTIFICATION

        if stage == ConversationStage.GREETING:
            greeting = "Hi there! I'm your VoiceAI scheduling assistant."
            if intent_result.intent in {"search", "quote"} and intent_result.slots:
                details_message, next_stage = await self._handle_discovery_stage(
                    stage=ConversationStage.INTENT_IDENTIFICATION,
                    intent_result=intent_result,
                    session_state=session_state,
                    session_id=session_id,
                    user_id=user_id,
                    trace_id=trace_id,
                )
                if details_message:
                    return f"{greeting} {details_message}", next_stage
            return (
                f"{greeting} Tell me the service you need and the area so I can search.",
                ConversationStage.INTENT_IDENTIFICATION,
            )

        if stage in (
            ConversationStage.INTENT_IDENTIFICATION,
            ConversationStage.SLOT_FILLING,
            ConversationStage.READY_TO_QUOTE,
        ):
            return await self._handle_discovery_stage(
                stage=stage,
                intent_result=intent_result,
                session_state=session_state,
                session_id=session_id,
                user_id=user_id,
                trace_id=trace_id,
            )

        if stage in (
            ConversationStage.QUOTE_PRESENTED,
            ConversationStage.AWAITING_HOLD_DECISION,
        ):
            return await self._handle_post_quote_stage(
                intent_result=intent_result,
                session_state=session_state,
                session_id=session_id,
                user_id=user_id,
                trace_id=trace_id,
            )

        if stage in (
            ConversationStage.HOLD_PLACED,
            ConversationStage.AWAITING_BOOKING_CONFIRMATION,
        ):
            return await self._handle_confirmation_stage(
                intent_result=intent_result,
                session_state=session_state,
                session_id=session_id,
                user_id=user_id,
                trace_id=trace_id,
            )

        if stage in (
            ConversationStage.BOOKING_CONFIRMED,
            ConversationStage.COMPLETED,
        ):
            return self._handle_completed_stage(session_state)

        # Fallback for undefined stages
        return (
            "I'm ready to help schedule a contractor. Let me know the service and area.",
            ConversationStage.INTENT_IDENTIFICATION,
        )

    async def _handle_discovery_stage(
        self,
        *,
        stage: ConversationStage,
        intent_result: IntentResult,
        session_state: dict[str, Any],
        session_id: str,
        user_id: str | None,
        trace_id: str,
    ) -> tuple[str, ConversationStage]:
        intent = intent_result.intent
        if intent not in {"search", "quote"}:
            if intent == "unknown":
                return (
                    "I can look up contractors once I know the service type and area.",
                    ConversationStage.INTENT_IDENTIFICATION,
                )
            if intent == "hold":
                return (
                    "Let's review a quote together first. Tell me the service and area you need.",
                    ConversationStage.INTENT_IDENTIFICATION,
                )
            if intent == "confirmation":
                return (
                    "We still need a quote and hold before I can confirm anything. What service should I search?",
                    ConversationStage.INTENT_IDENTIFICATION,
                )
            return (
                "Sure. What service do you need and where should I search?",
                ConversationStage.INTENT_IDENTIFICATION,
            )

        missing_slots = self.intent_service.missing_slots_for_intent(
            "search",
            session_state,
        )
        if missing_slots:
            question = self.intent_service.generate_clarifying_question(missing_slots)
            return question, ConversationStage.SLOT_FILLING

        slots = session_state.get("slots", {})
        specialization_id = slots.get("specialization_id") or slots.get("specialization")
        area = slots.get("area")
        if not specialization_id or not area:
            return (
                "I need both the service type and the area to keep going.",
                ConversationStage.SLOT_FILLING,
            )

        # Normalize specialization id key for downstream services
        slots["specialization_id"] = specialization_id

        quantity = slots.get("quantity") or slots.get("duration_hours") or 2
        try:
            quantity_value = float(quantity)
        except (TypeError, ValueError):
            quantity_value = 2.0

        unit = slots.get("unit") or "hour"
        contractor_id = slots.get("contractor_id")

        quote_result = await self.booking_workflow.generate_quote(
            specialization_id=specialization_id,
            area=area,
            quantity=quantity_value,
            unit=unit,
            contractor_id=contractor_id,
            session_id=session_id,
            trace_id=trace_id,
        )

        session_state.setdefault("providers", quote_result.providers)
        session_state["providers"] = quote_result.providers
        if quote_result.contractor_id:
            slots["contractor_id"] = quote_result.contractor_id
        if quote_result.quote:
            session_state.setdefault("quotes", {})
            session_state["quotes"]["latest"] = quote_result.quote

        if not quote_result.providers:
            return (
                "I couldn't find anyone just yet. Try a different area or service?",
                ConversationStage.INTENT_IDENTIFICATION,
            )

        return quote_result.message, ConversationStage.QUOTE_PRESENTED

    async def _handle_post_quote_stage(
        self,
        *,
        intent_result: IntentResult,
        session_state: dict[str, Any],
        session_id: str,
        user_id: str | None,
        trace_id: str,
    ) -> tuple[str, ConversationStage]:
        intent = intent_result.intent
        slots = session_state.get("slots", {})

        if intent in {"search", "quote"}:
            return await self._handle_discovery_stage(
                stage=ConversationStage.INTENT_IDENTIFICATION,
                intent_result=intent_result,
                session_state=session_state,
                session_id=session_id,
                user_id=user_id,
                trace_id=trace_id,
            )

        if intent == "hold":
            missing_slots = self.intent_service.missing_slots_for_intent(
                "hold",
                session_state,
            )
            if missing_slots:
                question = self.intent_service.generate_clarifying_question(missing_slots)
                return question, ConversationStage.AWAITING_HOLD_DECISION

            selected_contractor = slots.get("contractor_id")
            if not selected_contractor:
                providers = session_state.get("providers") or []
                if providers:
                    provider_ids = [p.get("contractor_id") for p in providers if p.get("contractor_id")]
                    provider_prompt = ", ".join([pid for pid in provider_ids if pid])
                    message = (
                        "Which contractor should I hold? "
                        f"Choose from: {provider_prompt}."
                    )
                else:
                    message = "Let me know which contractor you'd like me to hold."
                return message, ConversationStage.AWAITING_HOLD_DECISION

            payload = {
                "slots": slots,
                "quote": session_state.get("quotes", {}).get("latest"),
            }

            hold_result = await self.booking_workflow.create_hold(
                contractor_id=selected_contractor,
                user_id=user_id or "anonymous_user",
                ttl_secs=settings.HOLD_TTL_SECS,
                payload=payload,
                session_id=session_id,
                trace_id=trace_id,
            )

            if hold_result.ok and hold_result.hold_token:
                slots["hold_token"] = hold_result.hold_token
                slots["hold_expires_at"] = hold_result.expires_at
                return hold_result.message, ConversationStage.HOLD_PLACED

            return hold_result.message, ConversationStage.AWAITING_HOLD_DECISION

        if intent == "confirmation":
            return (
                "I'll need to place a hold first. Would you like me to reserve one of the contractors?",
                ConversationStage.AWAITING_HOLD_DECISION,
            )

        if intent == "cancellation":
            message = self._reset_session_state(session_state)
            return message, ConversationStage.INTENT_IDENTIFICATION

        return (
            "You can ask me to place a hold or request another quote.",
            ConversationStage.AWAITING_HOLD_DECISION,
        )

    async def _handle_confirmation_stage(
        self,
        *,
        intent_result: IntentResult,
        session_state: dict[str, Any],
        session_id: str,
        user_id: str | None,
        trace_id: str,
    ) -> tuple[str, ConversationStage]:
        intent = intent_result.intent
        slots = session_state.get("slots", {})

        if intent in {"search", "quote"}:
            return await self._handle_discovery_stage(
                stage=ConversationStage.INTENT_IDENTIFICATION,
                intent_result=intent_result,
                session_state=session_state,
                session_id=session_id,
                user_id=user_id,
                trace_id=trace_id,
            )

        if intent == "cancellation":
            message = self._reset_session_state(session_state)
            return message, ConversationStage.INTENT_IDENTIFICATION

        if intent != "confirmation":
            scheduled_iso = (
                intent_result.slots.get("scheduled_start_iso")
                or slots.get("scheduled_start_iso")
            )
            scheduled_phrase = (
                intent_result.slots.get("scheduled_phrase")
                or slots.get("scheduled_phrase")
            )

            if scheduled_iso:
                try:
                    scheduled_dt = datetime.fromisoformat(scheduled_iso)
                    scheduled_text = scheduled_dt.strftime("%B %d at %I:%M %p")
                except ValueError:
                    scheduled_text = scheduled_phrase or "that time"
                message = (
                    f"Just to confirm, you'd like the work scheduled for {scheduled_text.strip()}. "
                    "Should I go ahead and confirm the booking?"
                )
            elif scheduled_phrase:
                message = (
                    f"Just to confirm, you'd like the work scheduled for {scheduled_phrase.strip()}. "
                    "Should I go ahead and confirm the booking?"
                )
            else:
                message = "When you're ready to book, just say confirm."

            return message, ConversationStage.AWAITING_BOOKING_CONFIRMATION

        hold_token = slots.get("hold_token")
        if not hold_token:
            return (
                "I don't have a hold yet. Ask me to hold a contractor first.",
                ConversationStage.AWAITING_HOLD_DECISION,
            )

        start_iso = slots.get("scheduled_start_iso")
        if not start_iso:
            return (
                "What day and time should I schedule the work?",
                ConversationStage.AWAITING_BOOKING_CONFIRMATION,
            )

        try:
            start_ts = datetime.fromisoformat(start_iso)
        except ValueError:
            return (
                "I couldn't read that time. Could you restate the date and time?",
                ConversationStage.AWAITING_BOOKING_CONFIRMATION,
            )

        quantity = slots.get("quantity") or 2
        try:
            quantity_value = float(quantity)
        except (TypeError, ValueError):
            quantity_value = 2.0

        end_ts = start_ts + timedelta(hours=quantity_value)
        end_iso = end_ts.isoformat()

        contractor_id = slots.get("contractor_id")
        specialization_id = slots.get("specialization_id") or slots.get("specialization")
        if not contractor_id or not specialization_id:
            return (
                "I need to know which contractor and service we're booking. Could you confirm that?",
                ConversationStage.AWAITING_BOOKING_CONFIRMATION,
            )

        payload = {
            "slots": slots,
            "hold_token": hold_token,
            "idem_key": hold_token,
        }

        booking_result = await self.booking_workflow.confirm_booking(
            contractor_id=contractor_id,
            specialization_id=specialization_id,
            start_iso=start_iso,
            end_iso=end_iso,
            payload=payload,
            user_id=user_id or "anonymous_user",
            session_id=session_id,
            trace_id=trace_id,
        )

        if booking_result.ok:
            slots["booking_ref"] = booking_result.booking_ref
            slots["booking_id"] = booking_result.booking_id
            return booking_result.message, ConversationStage.BOOKING_CONFIRMED

        error_message = booking_result.message or "I couldn't confirm that booking due to a conflict."
        return error_message, ConversationStage.AWAITING_BOOKING_CONFIRMATION

    def _handle_completed_stage(
        self,
        session_state: dict[str, Any],
    ) -> tuple[str, ConversationStage]:
        slots = session_state.get("slots", {})
        booking_ref = slots.get("booking_ref")
        if booking_ref:
            message = (
                f"Your booking is confirmed under reference {booking_ref}. "
                "Let me know if you need help with anything else."
            )
        else:
            message = "Everything is wrapped up. Say the word if you need another booking."
        return message, ConversationStage.COMPLETED

    def _reset_session_state(self, session_state: dict[str, Any]) -> str:
        """Clear conversation-specific details while keeping the session id."""

        session_state.pop("providers", None)
        session_state.pop("quotes", None)
        session_state["slots"] = {}
        return "Okay, I've cleared the current request. What service should we look at next?"
