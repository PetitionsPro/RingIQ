"""Workflow step to create a contractor hold."""

from __future__ import annotations

from datetime import datetime
from agno.workflow import Step, StepInput, StepOutput

from app.services.hold_service import HoldService


def make_create_hold_step(hold_service: HoldService) -> Step:
    """Create the hold placement step executor."""

    async def _execute(step_input: StepInput) -> StepOutput:
        additional = step_input.additional_data or {}
        contractor_id = additional["contractor_id"]
        user_id = additional["user_id"]
        ttl_secs = additional.get("ttl_secs", 120)
        payload = additional.get("payload", {})
        trace_id = additional.get("trace_id", "workflow")
        session_id = additional.get("session_id", "unknown-session")

        result = await hold_service.create_hold(
            contractor_id=contractor_id,
            user_id=user_id,
            payload=payload,
            ttl_secs=ttl_secs,
            trace_id=trace_id,
            session_id=session_id,
        )

        if result.get("ok"):
            expires_at = result.get("expires_at")
            if isinstance(expires_at, datetime):
                expires_at_str = expires_at.isoformat()
            else:
                expires_at_str = str(expires_at) if expires_at else None

            return StepOutput(
                content={
                    "message": "Great, I placed a hold on that contractor. It will remain reserved for a bit while we confirm the booking.",
                    "ok": True,
                    "hold_token": result.get("hold_token"),
                    "expires_at": expires_at_str,
                },
            )

        held_by = result.get("held_by")
        message = "It looks like that contractor is already held by someone else."
        if held_by:
            message += f" Currently held by user {held_by}."

        return StepOutput(
            content={
                "message": message,
                "ok": False,
                "hold_token": None,
                "expires_at": None,
            },
        )

    return Step(name="create_hold", executor=_execute)
