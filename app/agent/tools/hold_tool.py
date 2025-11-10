"""Hold management tools for agent.

Exposes hold creation and cancellation functionality to the AI agent with
structured input/output schemas.
"""

from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field

from app.services.hold_service import HoldService


class HoldInput(BaseModel):
    """Input schema for hold creation tool."""
    
    contractor_id: str = Field(
        description="Contractor UUID to hold"
    )
    user_id: str = Field(
        description="User UUID creating the hold"
    )
    payload: dict[str, Any] = Field(
        description="Additional hold data"
    )
    ttl_secs: int = Field(
        default=120,
        description="Time-to-live in seconds"
    )
    trace_id: str = Field(
        description="Unique trace identifier for request"
    )
    session_id: str = Field(
        description="Session identifier"
    )


class HoldOutput(BaseModel):
    """Output schema for hold creation tool."""
    
    ok: bool = Field(
        description="Whether hold was successfully created"
    )
    hold_token: str | None = Field(
        description="Unique hold token if successful"
    )
    expires_at: datetime | None = Field(
        description="Expiration timestamp if successful"
    )
    held_by: str | None = Field(
        description="User ID who holds the contractor if failed"
    )


class CancelHoldInput(BaseModel):
    """Input schema for hold cancellation tool."""
    
    hold_token: str = Field(
        description="Unique hold token to cancel"
    )
    trace_id: str = Field(
        description="Unique trace identifier for request"
    )
    session_id: str = Field(
        description="Session identifier"
    )


class CancelHoldOutput(BaseModel):
    """Output schema for hold cancellation tool."""
    
    ok: bool = Field(
        description="Whether hold was successfully cancelled"
    )
    message: str = Field(
        description="Human-readable status message"
    )


class HoldTool:
    """Tool for creating temporary contractor holds.
    
    Thin wrapper that delegates to HoldService.
    
    Requirements: 3.1, 3.2
    """
    
    def __init__(self, hold_service: HoldService):
        """Initialize tool with service dependency.
        
        Args:
            hold_service: Service for hold operations
        """
        self.hold_service = hold_service
    
    async def execute(
        self,
        input: HoldInput
    ) -> HoldOutput:
        """Execute hold creation.
        
        Args:
            input: Structured input with hold parameters
            
        Returns:
            Structured output with hold status and token
        """
        result = await self.hold_service.create_hold(
            contractor_id=input.contractor_id,
            user_id=input.user_id,
            payload=input.payload,
            ttl_secs=input.ttl_secs,
            trace_id=input.trace_id,
            session_id=input.session_id
        )
        
        return HoldOutput(**result)


class CancelHoldTool:
    """Tool for cancelling existing holds.
    
    Thin wrapper that delegates to HoldService.
    
    Requirements: 4.1, 4.2
    """
    
    def __init__(self, hold_service: HoldService):
        """Initialize tool with service dependency.
        
        Args:
            hold_service: Service for hold operations
        """
        self.hold_service = hold_service
    
    async def execute(
        self,
        input: CancelHoldInput
    ) -> CancelHoldOutput:
        """Execute hold cancellation.
        
        Args:
            input: Structured input with hold token
            
        Returns:
            Structured output with cancellation status
        """
        result = await self.hold_service.cancel_hold(
            hold_token=input.hold_token,
            trace_id=input.trace_id,
            session_id=input.session_id
        )
        
        return CancelHoldOutput(**result)
