"""Provider search tool definition for the booking agent."""

import re
from typing import Any, TYPE_CHECKING

from agno.run import RunContext
from agno.tools import tool

if TYPE_CHECKING:  # pragma: no cover - imports used only for typing
    from app.services.contractor_service import ContractorService


ZIP_PATTERN = re.compile(r"\b(\d{5})(?:-\d{4})?\b")


@tool(
    name="store_specialization_choice",
    description=(
        "Record the canonical specialization_id for the user's request so it"
        " can be reused without asking again."
    ),
)
async def store_specialization_choice(
    run_context: RunContext,
    specialization_id: str,
) -> dict[str, Any]:
    """Persist the selected specialization in session state slots."""

    slots = run_context.session_state.setdefault("slots", {})
    slots["specialization_id"] = specialization_id

    return {
        "success": True,
        "specialization_id": specialization_id,
    }


@tool(
    name="store_service_location",
    description=(
        "Persist the user's service location details (address, city, or zip)."
        " Call this as soon as the user provides an address or zip code so the"
        " information is cached for later tool calls."
    ),
)
async def store_service_location(
    run_context: RunContext,
    location_text: str,
) -> dict[str, Any]:
    """Store the provided location details in the session state slots."""

    slots = run_context.session_state.setdefault("slots", {})
    slots["service_location_text"] = location_text

    zip_code = None
    area: str | None = None
    city: str | None = None

    zip_match = ZIP_PATTERN.search(location_text)
    if zip_match:
        zip_code = zip_match.group(1)
        area = zip_code

    normalized = location_text.lower()
    if "chicago" in normalized:
        city = "Chicago"
    elif "new york" in normalized:
        city = "New York"
    elif "los angeles" in normalized:
        city = "Los Angeles"

    if city is not None:
        area = city

    if area is None:
        area = location_text.strip()

    slots["zip_code"] = zip_code
    slots["area"] = area
    if city:
        slots["service_city"] = city

    return {
        "success": True,
        "location_text": location_text,
        "area": area,
        "zip_code": zip_code,
        "service_city": city,
    }


@tool(
    name="list_specializations",
    description=(
        "Retrieve the supported specialization IDs and titles so you can"
        " match user requests to canonical values."
    ),
)
async def list_specializations(
    run_context: RunContext,
) -> dict[str, Any]:
    """Return the specialization catalog and persist it in session state."""

    contractor_service: "ContractorService" = run_context.dependencies[
        "contractor_service"
    ]
    trace_id = run_context.dependencies.get("trace_id", "agent-run")
    session_id = run_context.session_id or "unknown-session"

    result = await contractor_service.list_specializations(
        trace_id=trace_id,
        session_id=session_id,
    )

    reference_data = run_context.session_state.setdefault("reference_data", {})
    reference_data["specializations"] = result.get("specializations", [])

    return result


@tool(
    name="provider_search",
    description=(
        "Look up contractors by specialization and service area. Use this"
        " tool before generating quotes, holds, or bookings. Use the"
        " canonical specialization_ids from the database (e.g. plumbing,"
        " electrical, kitchen-remodeling)."
    ),
)
async def provider_search(
    run_context: RunContext,
    specialization_id: str,
    area: str,
    limit: int = 5,
) -> dict[str, Any]:
    """Fetch providers and persist the selection context in session state."""

    contractor_service: "ContractorService" = run_context.dependencies[
        "contractor_service"
    ]
    trace_id = run_context.dependencies.get("trace_id", "agent-run")
    session_id = run_context.session_id or "unknown-session"

    result = await contractor_service.search_contractors(
        specialization_id=specialization_id,
        area=area,
        limit=limit,
        trace_id=trace_id,
        session_id=session_id,
    )

    slots = run_context.session_state.setdefault("slots", {})
    slots["specialization_id"] = specialization_id
    slots["area"] = area
    providers = result.get("providers", [])

    run_context.session_state["recent_providers"] = providers

    if providers:
        slots["available_contractors"] = [
            provider["contractor_id"] for provider in providers if "contractor_id" in provider
        ]
        slots.pop("no_providers_available", None)
    else:
        slots["available_contractors"] = []
        slots["no_providers_available"] = True
        slots.pop("contractor_id", None)

    reference_data = run_context.session_state.setdefault("reference_data", {})
    reference_data["last_provider_search"] = {
        "specialization_id": specialization_id,
        "area": area,
        "providers_found": len(providers),
    }

    result["providers_found"] = len(providers)
    result["has_availability"] = bool(providers)

    return result
