"""Quote calculation tool definition for the booking agent."""

from typing import Any, TYPE_CHECKING

from agno.run import RunContext
from agno.tools import tool

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.services.contractor_service import ContractorService


@tool(
    name="generate_quote",
    description=(
        "Calculate a price estimate for a contractor. Only call this after"
        " selecting a contractor and specialization."
    ),
)
async def generate_quote(
    run_context: RunContext,
    contractor_id: str,
    specialization_id: str,
    quantity: float,
    unit: str = "hour",
) -> dict[str, Any]:
    """Use contractor service to compute quote details."""

    contractor_service: "ContractorService" = run_context.dependencies[
        "contractor_service"
    ]
    trace_id = run_context.dependencies.get("trace_id", "agent-run")
    session_id = run_context.session_id or "unknown-session"

    result = await contractor_service.calculate_quote(
        contractor_id=contractor_id,
        specialization_id=specialization_id,
        quantity=quantity,
        unit=unit,
        trace_id=trace_id,
        session_id=session_id,
    )

    slots = run_context.session_state.setdefault("slots", {})
    slots["contractor_id"] = contractor_id
    slots["specialization_id"] = specialization_id
    slots["quantity"] = quantity
    slots["unit"] = unit
    run_context.session_state["last_quote"] = result

    return result
