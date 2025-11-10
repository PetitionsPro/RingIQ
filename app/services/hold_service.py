"""Hold service for two-phase commit hold operations.

Handles hold creation with Redis + Postgres atomicity and hold cancellation
with token verification.
"""

import uuid
from datetime import datetime, timedelta
from typing import Any
from redis.asyncio import Redis

from app.repositories.hold_repository import HoldRepository
from app.repositories.audit_repository import AuditRepository
from app.redis_helpers import set_hold, release_hold


class HoldService:
    """Service for hold-related business logic with two-phase commit."""
    
    def __init__(
        self,
        hold_repo: HoldRepository,
        audit_repo: AuditRepository,
        redis: Redis
    ):
        """Initialize service with dependencies.
        
        Args:
            hold_repo: Repository for hold database operations
            audit_repo: Repository for audit logging
            redis: Redis client for distributed holds
        """
        self.hold_repo = hold_repo
        self.audit_repo = audit_repo
        self.redis = redis
    
    async def create_hold(
        self,
        contractor_id: str,
        user_id: str,
        payload: dict[str, Any],
        ttl_secs: int,
        trace_id: str,
        session_id: str
    ) -> dict[str, Any]:
        """Two-phase commit: Redis lock + Postgres record.
        
        Phase 1: Acquire Redis lock with SETNX
        Phase 2: Insert Postgres hold record
        Compensate: Delete Redis key if Postgres fails
        
        Args:
            contractor_id: Contractor UUID to hold
            user_id: User UUID creating the hold
            payload: Additional hold data
            ttl_secs: Time-to-live in seconds
            trace_id: Unique trace identifier for request
            session_id: Session identifier
            
        Returns:
            Dictionary with 'ok', 'hold_token', 'expires_at', 'held_by'
            
        Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6
        """
        hold_key = f"hold:contractor:{contractor_id}"
        hold_token = str(uuid.uuid4())
        expires_at = datetime.utcnow() + timedelta(seconds=ttl_secs)
        
        # Phase 1: Acquire Redis lock
        redis_success = await set_hold(
            redis=self.redis,
            hold_key=hold_key,
            value_json={
                "hold_token": hold_token,
                "user_id": user_id,
                "contractor_id": contractor_id
            },
            ttl_secs=ttl_secs
        )
        
        if not redis_success:
            # Hold already exists - check who holds it
            existing_value = await self.redis.get(hold_key)
            held_by = None
            if existing_value:
                import json
                try:
                    data = json.loads(existing_value)
                    held_by = data.get("user_id")
                except json.JSONDecodeError:
                    pass
            
            # Write audit log for failed hold
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="hold_create_failed",
                payload={
                    "contractor_id": contractor_id,
                    "user_id": user_id,
                    "reason": "contractor_already_held",
                    "held_by": held_by
                }
            )
            
            return {
                "ok": False,
                "hold_token": None,
                "expires_at": None,
                "held_by": held_by
            }
        
        # Phase 2: Insert Postgres hold record
        try:
            hold_data = {
                "contractor_id": contractor_id,
                "user_id": user_id,
                "booking_payload": payload,
                "hold_token": hold_token,
                "status": "HELD",
                "expires_at": expires_at
            }
            
            await self.hold_repo.create_hold(hold_data)
            
            # Write audit log for successful hold
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="hold_create_success",
                payload={
                    "contractor_id": contractor_id,
                    "user_id": user_id,
                    "hold_token": hold_token,
                    "expires_at": expires_at.isoformat()
                }
            )
            
            return {
                "ok": True,
                "hold_token": hold_token,
                "expires_at": expires_at,
                "held_by": None
            }
        
        except Exception as e:
            # Compensating action: Delete Redis key
            await self.redis.delete(hold_key)
            
            # Write audit log for compensation
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="error",
                payload={
                    "error_type": type(e).__name__,
                    "message": str(e),
                    "operation": "hold_create_postgres_failed",
                    "compensation": "redis_key_deleted",
                    "contractor_id": contractor_id
                }
            )
            
            raise
    
    async def cancel_hold(
        self,
        hold_token: str,
        trace_id: str,
        session_id: str
    ) -> dict[str, Any]:
        """Cancel hold with token verification.
        
        Queries hold record, deletes Redis key with token verification,
        and updates Postgres status to CANCELLED.
        
        Args:
            hold_token: Unique hold token
            trace_id: Unique trace identifier for request
            session_id: Session identifier
            
        Returns:
            Dictionary with 'ok' and 'message'
            
        Requirements: 4.1, 4.2, 4.3, 4.4
        """
        try:
            # Query hold record
            hold = await self.hold_repo.find_by_token(hold_token)
            
            if hold is None:
                # Write audit log for not found
                await self.audit_repo.create_audit_log(
                    trace_id=trace_id,
                    session_id=session_id,
                    event_type="hold_cancel_failed",
                    payload={
                        "hold_token": hold_token,
                        "reason": "hold_not_found"
                    }
                )
                
                return {
                    "ok": False,
                    "message": "Hold not found"
                }
            
            contractor_id = hold["contractor_id"]
            hold_key = f"hold:contractor:{contractor_id}"
            
            # Delete Redis key with token verification
            redis_released = await release_hold(
                redis=self.redis,
                hold_key=hold_key,
                owner_token=hold_token
            )
            
            # Update Postgres status regardless of Redis result
            # (Redis key may have expired naturally)
            postgres_updated = await self.hold_repo.update_status(
                hold_token=hold_token,
                status="CANCELLED"
            )
            
            if postgres_updated:
                # Write audit log for successful cancellation
                await self.audit_repo.create_audit_log(
                    trace_id=trace_id,
                    session_id=session_id,
                    event_type="hold_cancel_success",
                    payload={
                        "hold_token": hold_token,
                        "contractor_id": contractor_id,
                        "redis_released": redis_released
                    }
                )
                
                return {
                    "ok": True,
                    "message": "Hold cancelled successfully"
                }
            else:
                # Write audit log for failed update
                await self.audit_repo.create_audit_log(
                    trace_id=trace_id,
                    session_id=session_id,
                    event_type="hold_cancel_failed",
                    payload={
                        "hold_token": hold_token,
                        "reason": "postgres_update_failed"
                    }
                )
                
                return {
                    "ok": False,
                    "message": "Failed to update hold status"
                }
        
        except Exception as e:
            # Write audit log for error
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="error",
                payload={
                    "error_type": type(e).__name__,
                    "message": str(e),
                    "operation": "hold_cancel",
                    "hold_token": hold_token
                }
            )
            
            raise
