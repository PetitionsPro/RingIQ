"""Booking service for booking confirmation and chat orchestration.

Handles idempotent booking transactions, booking queries, and main chat
message orchestration with session locking.
"""

import uuid
from datetime import datetime
from typing import Any
from redis.asyncio import Redis
import asyncpg

from app.repositories.booking_repository import BookingRepository
from app.repositories.hold_repository import HoldRepository
from app.repositories.contractor_repository import ContractorRepository
from app.repositories.idempotency_repository import IdempotencyRepository
from app.repositories.audit_repository import AuditRepository
from app.services.session_service import SessionService
from app.services.intent_service import IntentService
from app.redis_helpers import acquire_lock, release_lock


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
        session_service: SessionService,
        intent_service: IntentService,
        redis: Redis
    ):
        """Initialize service with dependencies.
        
        Args:
            booking_repo: Repository for booking database operations
            hold_repo: Repository for hold database operations
            contractor_repo: Repository for contractor database operations
            idempotency_repo: Repository for idempotency operations
            audit_repo: Repository for audit logging
            session_service: Service for session state management
            intent_service: Service for intent detection
            redis: Redis client for distributed locking
        """
        self.booking_repo = booking_repo
        self.hold_repo = hold_repo
        self.contractor_repo = contractor_repo
        self.idempotency_repo = idempotency_repo
        self.audit_repo = audit_repo
        self.session_service = session_service
        self.intent_service = intent_service
        self.redis = redis
    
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
        agent: Any
    ) -> dict[str, Any]:
        """Main orchestration: lock, intent, agent, state, audit.
        
        Acquires session lock, loads state, detects intent, runs agent,
        saves state, and releases lock.
        
        Args:
            session_id: Unique session identifier
            transcript: User transcript text
            user_id: Optional user UUID
            trace_id: Unique trace identifier for request
            agent: Agno BookingAgent instance
            
        Returns:
            Dictionary with 'reply_text'
            
        Raises:
            SessionLockedException: If session lock cannot be acquired
            
        Requirements: 7.1, 7.2, 7.5, 7.6, 10.1, 10.2, 10.3, 10.4, 10.5,
                     11.4, 11.5, 13.1, 13.2, 13.3, 13.4, 14.3
        """
        lock_key = f"lock:session:{session_id}"
        lock_owner = str(uuid.uuid4())
        lock_ttl_ms = 5000
        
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
            
            # Load session state
            session_state = await self.session_service.load_session_state(
                session_id=session_id
            )
            
            # Detect intent and slots
            intent_result = await self.intent_service.detect_intent_and_slots(
                transcript=transcript,
                session_state=session_state
            )
            
            # Write audit log for intent detection
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="intent_detected",
                payload={
                    "intent": intent_result.intent,
                    "slots": intent_result.slots,
                    "confidence": intent_result.confidence
                }
            )
            
            # Merge slots into session state
            session_state = self.session_service.apply_slot_updates(
                session_state=session_state,
                slots=intent_result.slots
            )
            
            # Check for missing slots
            missing_slots = self.intent_service.missing_slots_for_intent(
                intent=intent_result.intent,
                session_state=session_state
            )
            
            if missing_slots:
                # Generate clarifying question
                reply_text = self.intent_service.generate_clarifying_question(
                    missing_slots=missing_slots
                )
            else:
                # Run agent with transcript
                # TODO: Implement actual agent execution when Agno integration is ready
                # For now, return a placeholder response
                reply_text = f"I detected your intent as '{intent_result.intent}'. Agent execution will be implemented with Agno integration."
            
            # Save session state
            await self.session_service.save_session_state(
                session_id=session_id,
                state=session_state
            )
            
            # Write audit log for response
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="chat_response",
                payload={
                    "transcript": transcript,
                    "reply_text": reply_text
                }
            )
            
            return {
                "reply_text": reply_text
            }
        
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
