"""Scheduling utilities for interpreting user-provided appointment times."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict

import dateparser
from agno.run import RunContext
from agno.tools import tool

from app.agent.tools.datetime_tool import build_current_datetime_payload


def _get_reference_datetime(session_state: Dict[str, Any]) -> datetime:
    """Locate or generate the reference datetime for relative parsing."""

    reference_data = session_state.setdefault("reference_data", {})
    current_dt = reference_data.get("current_datetime")

    if not current_dt or "local_iso" not in current_dt:
        current_dt = build_current_datetime_payload()
        reference_data["current_datetime"] = current_dt

    try:
        return datetime.fromisoformat(current_dt["local_iso"])
    except (TypeError, ValueError):
        payload = build_current_datetime_payload()
        reference_data["current_datetime"] = payload
        return datetime.fromisoformat(payload["local_iso"])


@tool(
    name="parse_schedule_reference",
    description=(
        "Normalize the appointment time the user mentioned (e.g. 'this Wednesday"
        " at 10 AM') into a concrete timestamp. Use this so you can confirm"
        " details without asking the user for the exact date."),
)
async def parse_schedule_reference(
    run_context: RunContext,
    time_phrase: str,
) -> Dict[str, Any]:
    """Parse a natural language schedule reference into structured data."""

    session_state = run_context.session_state
    reference_dt = _get_reference_datetime(session_state)

    tz_name = None
    if reference_dt.tzinfo is not None:
        tz_name = (
            getattr(reference_dt.tzinfo, "key", None)
            or getattr(reference_dt.tzinfo, "zone", None)
            or reference_dt.tzinfo.tzname(reference_dt)
        )

    settings = {
        "PREFER_DATES_FROM": "future",
        "RELATIVE_BASE": reference_dt,
        "RETURN_AS_TIMEZONE_AWARE": True,
    }
    if tz_name:
        settings["TIMEZONE"] = tz_name
        settings["TO_TIMEZONE"] = tz_name

    parsed_dt = dateparser.parse(
        time_phrase,
        settings=settings,
        languages=["en"],
    )

    if parsed_dt is None:
        return {
            "success": False,
            "message": (
                "Unable to interpret the schedule. Ask the user for a specific"
                " date and time."),
        }

    slots = session_state.setdefault("slots", {})
    slots["scheduled_phrase"] = time_phrase
    slots["scheduled_start_iso"] = parsed_dt.isoformat()
    slots["scheduled_date"] = parsed_dt.strftime("%Y-%m-%d")
    slots["scheduled_time"] = parsed_dt.strftime("%H:%M")

    return {
        "success": True,
        "scheduled_start_iso": parsed_dt.isoformat(),
        "scheduled_date": parsed_dt.strftime("%Y-%m-%d"),
        "scheduled_time": parsed_dt.strftime("%H:%M"),
        "timezone": (
            getattr(parsed_dt.tzinfo, "key", None)
            or getattr(parsed_dt.tzinfo, "zone", None)
            or (parsed_dt.tzinfo.tzname(parsed_dt) if parsed_dt.tzinfo else None)
        ),
        "reference_base": reference_dt.isoformat(),
        "phrase": time_phrase,
    }
