"""Agent setup and configuration for the Voice Booking assistant."""

from __future__ import annotations

from typing import Any

from agno.agent import Agent
from agno.models.google import Gemini

try:  # pragma: no cover - optional dependency for future provider support
    from agno.models.openai import OpenAI
except ImportError:  # pragma: no cover - OpenAI support optional
    OpenAI = None

from app.agent.tools.booking_tool import booking_status, confirm_booking
from app.agent.tools.datetime_tool import get_current_datetime
from app.agent.tools.hold_tool import cancel_hold, create_hold
from app.agent.tools.schedule_tool import parse_schedule_reference
from app.agent.tools.provider_tool import (
    list_specializations,
    provider_search,
    store_specialization_choice,
    store_service_location,
)
from app.agent.tools.quote_tool import generate_quote
from app.config import settings


# System prompt with guardrails and behavioral expectations for the agent
SYSTEM_PROMPT = """You are BookingAgent, a helpful assistant coordinating in-home contractor bookings for VoiceAI users.

Follow these operating rules:
- Ask concise clarifying questions only when information is missing, and reuse values already stored in session state instead of asking again.
- Maintain this plan: (1) capture the service location (address or zip), (2) determine the specialization_id, (3) resolve the appointment time, then (4) search for providers and proceed with quotes, holds, or bookings.
- After the user shares an address or zip code, call the store_service_location tool immediately so the details are saved for later.
- Once the user specifies the service, call store_specialization_choice with the correct specialization_id (use list_specializations if you need to confirm). This ensures the value is available for provider_search, holds, and bookings.
- Search for contractors before quoting, holding, or booking to ensure current availability.
- If provider_search returns no providers, apologize and let the user know there is no availability yet, suggest a different time or service, and do not call generate_quote, create_hold, or confirm_booking until availability changes.
- Present quotes and holds clearly, including timing and any required follow-up actions.
- When the user provides a schedule, call parse_schedule_reference right away so the normalized datetime is stored before you move on.
- When the user asks to place a hold, call create_hold with the selected contractor, location, and scheduled time. Do not claim the hold succeeded unless the tool response returns ok=True.
- When the user confirms they want to book, call confirm_booking with the active hold. If no hold exists yet, place one first.
- Never initiate a booking unless the user gives an explicit, unambiguous confirmation (e.g. "confirm", "yes book it").
- Keep responses conversational, limited to two short sentences, and optimized for text-to-speech output.
- When you call tools that need a specialization_id, always use the canonical IDs from the database: plumbing, electrical, kitchen-remodeling, bathroom-remodeling, basement-finishing, exterior-work, indoor-painting, stone-veneer, deck-building, flip-rehab, flooring, roofing.
- If you are unsure which specialization_id fits the user's request, call the list_specializations tool to refresh the available options before proceeding.
- Whenever you need the current date or time to interpret the user's request, call the get_current_datetime tool and use its results instead of asking the user.
- When the user references times like "this Wednesday at 10 AM", call the parse_schedule_reference tool so you can store the normalized appointment time and confirm it back to the user.
- As soon as you have both specialization_id and service area, call provider_search to gather available contractors before moving forward.
"""


def _initial_session_state() -> dict[str, Any]:
    """Build a fresh session state structure for the agent."""

    return {
        "slots": {},
        "recent_providers": [],
        "last_quote": None,
        "active_hold": None,
        "last_booking": None,
        "last_booking_lookup": None,
        "reference_data": {},
    }


def _build_model() -> Any:
    """Create the LLM model instance based on configuration."""

    model_id = settings.MODEL_ID or settings.GEMINI_MODEL_ID
    provider = (settings.MODEL_PROVIDER or "google").lower()

    if provider == "google":
        return Gemini(id=model_id)

    if provider == "openai":
        if OpenAI is None:
            raise RuntimeError(
                "OpenAI model support not available. Install agno openai extras or"
                " provide a compatible model class."
            )
        return OpenAI(id=model_id)

    raise ValueError(f"Unsupported model provider: {settings.MODEL_PROVIDER}")


def create_booking_agent() -> Agent:
    """Instantiate the Agno agent with configured model and booking tools."""

    agent_kwargs: dict[str, Any] = {
        "name": "BookingAgent",
        "model": _build_model(),
        "instructions": SYSTEM_PROMPT,
        "tools": [
            get_current_datetime,
            parse_schedule_reference,
            store_service_location,
            store_specialization_choice,
            list_specializations,
            provider_search,
            generate_quote,
            create_hold,
            cancel_hold,
            confirm_booking,
            booking_status,
        ],
        "session_state": _initial_session_state(),
        "add_session_state_to_context": True,
        "markdown": False,
    }

    return Agent(**agent_kwargs)
