"""Booking management tool definitions for the booking agent."""

from __future__ import annotations

from datetime import datetime
from typing import Any, TYPE_CHECKING
from uuid import uuid4

from agno.run import RunContext
from agno.tools import tool

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.services.booking_service import BookingService


def _parse_iso_timestamp(value: str) -> datetime:
    """Parse ISO formatted timestamps for booking windows."""

    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:  # Simple validation for LLM supplied values
        raise ValueError("Timestamps must be ISO-8601 formatted strings") from exc


@tool(
    name="confirm_booking",
    description=(
        "Confirm a booking after the user explicitly authorizes it. Ensure"
        " a hold exists and collect start/end times before calling."
    ),
)
async def confirm_booking(
    run_context: RunContext,
    contractor_id: str,
    specialization_id: str,
    start_iso: str,
    end_iso: str,
    payload: dict[str, Any] | None = None,
    user_id: str | None = None,
    hold_token: str | None = None,
    idem_key: str | None = None,
) -> dict[str, Any]:
    """Finalize a booking and persist the outcome."""

    booking_service: "BookingService" = run_context.dependencies["booking_service"]
    trace_id = run_context.dependencies.get("trace_id", "agent-run")
    session_id = run_context.session_id or "unknown-session"
    resolved_user_id = user_id or run_context.user_id or "anonymous_user"
    start_ts = _parse_iso_timestamp(start_iso)
    end_ts = _parse_iso_timestamp(end_iso)

    booking_payload = dict(payload or {})
    if hold_token:
        booking_payload.setdefault("hold_token", hold_token)
    else:
        active_hold = run_context.session_state.get("active_hold")
        if isinstance(active_hold, dict) and active_hold.get("hold_token"):
            booking_payload.setdefault("hold_token", active_hold["hold_token"])

    result = await booking_service.confirm_booking(
        idem_key=idem_key or uuid4().hex,
        user_id=resolved_user_id,
        contractor_id=contractor_id,
        specialization_id=specialization_id,
        start_ts=start_ts,
        end_ts=end_ts,
        payload=booking_payload,
        trace_id=trace_id,
        session_id=session_id,
    )

    if result.get("ok"):
        run_context.session_state["last_booking"] = {
            "booking_id": result.get("booking_id"),
            "booking_ref": result.get("booking_ref"),
            "contractor_id": contractor_id,
            "start_iso": start_iso,
            "end_iso": end_iso,
        }
        run_context.session_state.pop("active_hold", None)
    else:
        last_booking = run_context.session_state.get("last_booking")
        if not isinstance(last_booking, dict):
            last_booking = {}
            run_context.session_state["last_booking"] = last_booking
        last_booking["error"] = result.get("error")

    return result


@tool(
    name="booking_status",
    description="Retrieve booking information by reference or for the current user.",
)
async def booking_status(
    run_context: RunContext,
    booking_ref: str | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    """Check existing booking records."""

    booking_service: "BookingService" = run_context.dependencies["booking_service"]
    resolved_user_id = user_id or run_context.user_id

    result = await booking_service.query_booking_status(
        booking_ref=booking_ref,
        user_id=resolved_user_id,
    )

    run_context.session_state["last_booking_lookup"] = result
    return result
