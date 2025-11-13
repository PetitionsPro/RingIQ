"""Utility helpers shared across booking workflow steps."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Optional


def format_providers_for_message(
    providers: Iterable[Dict[str, object]]
) -> List[Dict[str, object]]:
    """Normalize provider payloads for downstream usage."""

    normalized: List[Dict[str, object]] = []
    for provider in providers:
        normalized.append(
            {
                "contractor_id": provider.get("contractor_id"),
                "name": provider.get("display_name") or provider.get("name"),
                "hourly_rate": provider.get("hourly_rate"),
                "rating": provider.get("rating"),
                "slots_available": provider.get("slots_available"),
            }
        )
    return normalized


def pick_provider_id(providers: Iterable[Dict[str, object]]) -> Optional[str]:
    """Select the first contractor id from provider search results."""

    for provider in providers:
        contractor_id = provider.get("contractor_id")
        if isinstance(contractor_id, str) and contractor_id:
            return contractor_id
    return None


def duration_hours(
    start_iso: str,
    end_iso: Optional[str] = None,
    default_hours: float = 2.0,
) -> float:
    """Compute the duration in hours between two ISO timestamps."""

    start = datetime.fromisoformat(start_iso)
    if end_iso:
        end = datetime.fromisoformat(end_iso)
    else:
        end = start + timedelta(hours=default_hours)
    return max((end - start).total_seconds() / 3600, default_hours)
