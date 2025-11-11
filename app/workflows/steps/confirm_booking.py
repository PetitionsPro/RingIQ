"""Workflow step to confirm a booking."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, Any, Awaitable, Callable

from agno.workflow import Step, StepInput, StepOutput

ConfirmBookingCallable = Callable[
    [
        str,
        str,
        str,
        str,
        datetime,
        datetime,
        Dict[str, Any],
        str,
        str,
    ],
    Awaitable[Dict[str, Any]],
]


def make_confirm_booking_step(confirm_booking: ConfirmBookingCallable) -> Step:
    """Create the booking confirmation step executor."""

    async def _execute(step_input: StepInput) -> StepOutput:
        additional = step_input.additional_data or {}
        contractor_id = additional["contractor_id"]
        specialization_id = additional["specialization_id"]
        start_iso = additional["start_iso"]
        end_iso = additional["end_iso"]
        payload = additional.get("payload", {})
        user_id = additional["user_id"]
        trace_id = additional.get("trace_id", "workflow")
        session_id = additional.get("session_id", "unknown-session")

        result = await confirm_booking(
            idem_key=payload.get("idem_key") or payload.get("hold_token") or start_iso,
            user_id=user_id,
            contractor_id=contractor_id,
            specialization_id=specialization_id,
            start_ts=datetime.fromisoformat(start_iso),
            end_ts=datetime.fromisoformat(end_iso),
            payload=payload,
            trace_id=trace_id,
            session_id=session_id,
        )

        if result.get("ok"):
            message = (
                "Your booking is confirmed! Reference "
                f"{result.get('booking_ref')} — I'll send the contractor details shortly."
            )
        else:
            message = "I wasn't able to confirm the booking due to a conflict."

        return StepOutput(
            content={
                "message": message,
                "ok": result.get("ok", False),
                "booking_ref": result.get("booking_ref"),
                "booking_id": result.get("booking_id"),
                "error": result.get("error"),
            },
        )

    return Step(name="confirm_booking", executor=_execute)
