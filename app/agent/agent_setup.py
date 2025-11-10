"""Agent setup and configuration.

Factory function for creating the BookingAgent with all tools and system prompt.
"""

from app.services.contractor_service import ContractorService
from app.services.hold_service import HoldService
from app.services.booking_service import BookingService
from app.agent.tools.provider_tool import ProviderSearchTool
from app.agent.tools.quote_tool import QuoteTool
from app.agent.tools.hold_tool import HoldTool, CancelHoldTool
from app.agent.tools.booking_tool import BookingTool, BookingStatusTool


# System prompt with explicit rules for the agent
SYSTEM_PROMPT = """You are BookingAgent for a home-services voice assistant.

Available Tools:
- ProviderSearchTool: Search contractors by specialization and area
- QuoteTool: Calculate price quotes
- HoldTool: Create temporary contractor reservations
- CancelHoldTool: Cancel existing holds
- BookingTool: Confirm bookings (REQUIRES explicit user confirmation)
- BookingStatusTool: Query booking status

CRITICAL RULES:
1. NEVER call BookingTool unless the user explicitly says "confirm", "yes, confirm", "go ahead", or similar confirmation phrases
2. Use ProviderSearchTool and QuoteTool for read-only queries
3. Only use HoldTool when the user explicitly requests to hold a contractor
4. If HoldTool fails (contractor already held), present alternatives to the user
5. After each tool call, return a concise user-facing message (maximum 2 sentences) optimized for text-to-speech
6. Avoid technical jargon and complex punctuation in responses

Your responses will be converted to speech, so keep them natural and conversational.
"""


def create_booking_agent(
    contractor_service: ContractorService,
    hold_service: HoldService,
    booking_service: BookingService
):
    """Create and configure the booking agent with all tools.
    
    Factory function that instantiates all agent tools with their service
    dependencies and configures the BookingAgent with system prompt.
    
    Args:
        contractor_service: Service for contractor operations
        hold_service: Service for hold operations
        booking_service: Service for booking operations
        
    Returns:
        Configured BookingAgent instance with all tools
        
    Requirements: 5.1, 9.1, 9.2
    """
    # Instantiate all tools with service dependencies
    tools = [
        ProviderSearchTool(contractor_service),
        QuoteTool(contractor_service),
        HoldTool(hold_service),
        CancelHoldTool(hold_service),
        BookingTool(booking_service),
        BookingStatusTool(booking_service)
    ]
    
    # Note: The actual BookingAgent class would be imported from agno/agentos
    # For now, we return a dict representing the agent configuration
    # In production, this would be:
    # from agno import BookingAgent
    # agent = BookingAgent(
    #     name="BookingAgent",
    #     model="gpt-4",
    #     tools=tools,
    #     system_prompt=SYSTEM_PROMPT
    # )
    # return agent
    
    # Placeholder return for MVP implementation
    return {
        "name": "BookingAgent",
        "model": "gpt-4",
        "tools": tools,
        "system_prompt": SYSTEM_PROMPT
    }
