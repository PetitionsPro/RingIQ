"""Date and time helper tools for the booking agent."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Dict

from agno.run import RunContext
from agno.tools import tool

try:  # pragma: no cover - Python < 3.9 compatibility guard
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - fallback when zoneinfo unavailable
    ZoneInfo = None  # type: ignore[misc]

from app.config import settings


def _get_local_datetime() -> tuple[datetime, str]:
    """Return the current datetime localized to the configured timezone."""

    timezone_name = settings.LOCAL_TIMEZONE

    if ZoneInfo is None:
        return datetime.now(), timezone_name

    try:
        tz = ZoneInfo(timezone_name)
    except Exception:  # pragma: no cover - fallback when tzdata missing
        return datetime.now(), timezone_name

    return datetime.now(tz), timezone_name


def build_current_datetime_payload() -> Dict[str, Any]:
    """Build the payload describing the current local and UTC datetime."""

    local_now, timezone_name = _get_local_datetime()
    utc_now = datetime.now(UTC)

    return {
        "local_iso": local_now.isoformat(),
        "date": local_now.strftime("%Y-%m-%d"),
        "weekday": local_now.strftime("%A"),
        "time": local_now.strftime("%H:%M"),
        "timezone": timezone_name,
        "utc_iso": utc_now.isoformat(),
    }


@tool(
    name="get_current_datetime",
    description=(
        "Fetch the current date and time to resolve user references like "
        '"today" or "this Wednesday". Use this tool instead of asking the '
        "user for the current date."
    ),
)
async def get_current_datetime(run_context: RunContext) -> Dict[str, Any]:
    """Provide the current date/time in multiple formats and cache it."""

    payload = build_current_datetime_payload()

    reference_data = run_context.session_state.setdefault("reference_data", {})
    reference_data["current_datetime"] = payload

    return payload
