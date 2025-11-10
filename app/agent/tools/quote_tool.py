"""Quote calculation tool for agent.

Exposes quote calculation functionality to the AI agent with structured
input/output schemas.
"""

from typing import Any
from pydantic import BaseModel, Field

from app.services.contractor_service import ContractorService


class QuoteInput(BaseModel):
    """Input schema for quote tool."""
    
    contractor_id: str = Field(
        description="Contractor UUID"
    )
    specialization_id: str = Field(
        description="Specialization ID"
    )
    quantity: float = Field(
        description="Quantity of units (e.g., hours)"
    )
    unit: str = Field(
        description="Unit type (e.g., 'hour', 'day')"
    )
    trace_id: str = Field(
        description="Unique trace identifier for request"
    )
    session_id: str = Field(
        description="Session identifier"
    )


class QuoteOutput(BaseModel):
    """Output schema for quote tool."""
    
    amount: float = Field(
        description="Total calculated amount"
    )
    currency: str = Field(
        description="Currency code (e.g., 'USD')"
    )
    breakdown: dict[str, Any] = Field(
        description="Detailed breakdown with hourly_rate, quantity, unit"
    )


class QuoteTool:
    """Tool for calculating price quotes.
    
    Thin wrapper that delegates to ContractorService.
    
    Requirements: 2.1, 2.2
    """
    
    def __init__(self, contractor_service: ContractorService):
        """Initialize tool with service dependency.
        
        Args:
            contractor_service: Service for contractor operations
        """
        self.contractor_service = contractor_service
    
    async def execute(
        self,
        input: QuoteInput
    ) -> QuoteOutput:
        """Execute quote calculation.
        
        Args:
            input: Structured input with quote parameters
            
        Returns:
            Structured output with amount, currency, and breakdown
        """
        result = await self.contractor_service.calculate_quote(
            contractor_id=input.contractor_id,
            specialization_id=input.specialization_id,
            quantity=input.quantity,
            unit=input.unit,
            trace_id=input.trace_id,
            session_id=input.session_id
        )
        
        return QuoteOutput(**result)
