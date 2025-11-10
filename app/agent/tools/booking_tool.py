"""Booking management tools for agent.

Exposes booking confirmation and status query functionality to the AI agent
with structured input/output schemas.
"""

from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field

from app.services.booking_service import BookingService


class BookingInput(BaseModel):
    """Input schema for booking confirmation tool."""
    
    idem_key: str = Field(
        description="Unique idempotency key (REQUIRED)"
    )
    user_id: str = Field(
        description="User UUID"
    )
    contractor_id: str = Field(
        description="Contractor UUID"
    )
    specialization_id: str = Field(
        description="Specialization ID"
    )
    start_ts: datetime = Field(
        description="Booking start timestamp"
    )
    end_ts: datetime = Field(
        description="Booking end timestamp"
    )
    payload: dict[str, Any] = Field(
        description="Additional booking data"
    )
    trace_id: str = Field(
        description="Unique trace identifier for request"
    )
    session_id: str = Field(
        description="Session identifier"
    )


class BookingOutput(BaseModel):
    """Output schema for booking confirmation tool."""
    
    ok: bool = Field(
        description="Whether booking was successfully confirmed"
    )
    booking_id: str | None = Field(
        description="Booking UUID if successful"
    )
    booking_ref: str | None = Field(
        description="Human-readable booking reference if successful"
    )
    error: str | None = Field(
        description="Error code if failed (e.g., 'booking_conflict')"
    )


class BookingStatusInput(BaseModel):
    """Input schema for booking status query tool."""
    
    booking_ref: str | None = Field(
        default=None,
        description="Optional booking reference to query specific booking"
    )
    user_id: str | None = Field(
        default=None,
        description="Optional user ID to query all user bookings"
    )


class BookingStatusOutput(BaseModel):
    """Output schema for booking status query tool."""
    
    bookings: list[dict[str, Any]] = Field(
        description="List of booking records"
    )


class BookingTool:
    """Tool for confirming bookings.
    
    Thin wrapper that delegates to BookingService.
    CRITICAL: Should only be called when user explicitly confirms.
    
    Requirements: 5.1, 5.2, 14.3
    """
    
    def __init__(self, booking_service: BookingService):
        """Initialize tool with service dependency.
        
        Args:
            booking_service: Service for booking operations
        """
        self.booking_service = booking_service
    
    async def execute(
        self,
        input: BookingInput
    ) -> BookingOutput:
        """Execute booking confirmation.
        
        Args:
            input: Structured input with booking parameters
            
        Returns:
            Structured output with booking status and reference
        """
        result = await self.booking_service.confirm_booking(
            idem_key=input.idem_key,
            user_id=input.user_id,
            contractor_id=input.contractor_id,
            specialization_id=input.specialization_id,
            start_ts=input.start_ts,
            end_ts=input.end_ts,
            payload=input.payload,
            trace_id=input.trace_id,
            session_id=input.session_id
        )
        
        return BookingOutput(**result)


class BookingStatusTool:
    """Tool for querying booking status.
    
    Thin wrapper that delegates to BookingService.
    
    Requirements: 5.4, 14.3
    """
    
    def __init__(self, booking_service: BookingService):
        """Initialize tool with service dependency.
        
        Args:
            booking_service: Service for booking operations
        """
        self.booking_service = booking_service
    
    async def execute(
        self,
        input: BookingStatusInput
    ) -> BookingStatusOutput:
        """Execute booking status query.
        
        Args:
            input: Structured input with query parameters
            
        Returns:
            Structured output with booking list
        """
        result = await self.booking_service.query_booking_status(
            booking_ref=input.booking_ref,
            user_id=input.user_id
        )
        
        return BookingStatusOutput(**result)
