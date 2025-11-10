"""Hold management tool definitions for the booking agent."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from agno.run import RunContext
from agno.tools import tool

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.services.hold_service import HoldService


@tool(
    name="create_hold",
    description=
    "Place a temporary hold on a contractor once the user requests to reserve them.",
)
async def create_hold(
    run_context: RunContext,
    contractor_id: str,
    user_id: str | None = None,
    ttl_secs: int | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Reserve a contractor slot and update the session state."""

    hold_service: "HoldService" = run_context.dependencies["hold_service"]
    default_ttl = run_context.dependencies.get("hold_ttl_secs")
    resolved_ttl = ttl_secs or default_ttl or 120
    resolved_user_id = user_id or run_context.user_id or "anonymous_user"
    trace_id = run_context.dependencies.get("trace_id", "agent-run")
    session_id = run_context.session_id or "unknown-session"
    hold_payload = dict(payload or {})
    hold_payload.setdefault("source", "voice_agent")

    result = await hold_service.create_hold(
        contractor_id=contractor_id,
        user_id=resolved_user_id,
        payload=hold_payload,
        ttl_secs=resolved_ttl,
        trace_id=trace_id,
        session_id=session_id,
    )

    slots = run_context.session_state.setdefault("slots", {})
    slots["contractor_id"] = contractor_id

    if result.get("ok"):
        run_context.session_state["active_hold"] = {
            "hold_token": result["hold_token"],
            "contractor_id": contractor_id,
            "expires_at": result.get("expires_at").isoformat()
            if result.get("expires_at")
            else None,
        }
    else:
        run_context.session_state.pop("active_hold", None)

    return result


@tool(
    name="cancel_hold",
    description="Cancel an existing contractor hold when the user backs out.",
)
async def cancel_hold(
    run_context: RunContext,
    hold_token: str,
) -> dict[str, Any]:
    """Cancel the active hold and clear it from session state."""

    hold_service: "HoldService" = run_context.dependencies["hold_service"]
    trace_id = run_context.dependencies.get("trace_id", "agent-run")
    session_id = run_context.session_id or "unknown-session"

    result = await hold_service.cancel_hold(
        hold_token=hold_token,
        trace_id=trace_id,
        session_id=session_id,
    )

    if result.get("ok"):
        run_context.session_state.pop("active_hold", None)

    return result
