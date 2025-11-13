"""Validation helpers for workflow inputs."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple


def _slots(session_state: Dict[str, Any]) -> Dict[str, Any]:
    return session_state.get("slots", {})


def normalize_quantity(value: Any, default: float = 2.0) -> float:
    """Coerce quantity values to a positive float with a sensible default."""

    try:
        quantity = float(value)
    except (TypeError, ValueError):
        return default

    if quantity <= 0:
        return default
    return quantity


def validate_quote_inputs(session_state: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """Collect and validate inputs required for quote generation."""

    slots = _slots(session_state)
    specialization_id = slots.get("specialization_id") or slots.get("specialization")
    area = slots.get("area")
    contractor_id = slots.get("contractor_id")
    quantity = normalize_quantity(slots.get("quantity") or slots.get("duration_hours"))
    unit = slots.get("unit") or "hour"

    missing: List[str] = []
    if not specialization_id:
        missing.append("specialization")
    if not area:
        missing.append("area")

    return (
        {
            "specialization_id": specialization_id,
            "area": area,
            "quantity": quantity,
            "unit": unit,
            "contractor_id": contractor_id,
        },
        missing,
    )


def validate_hold_inputs(session_state: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """Collect values needed to create a hold."""

    slots = _slots(session_state)
    contractor_id = slots.get("contractor_id")
    hold_token = slots.get("hold_token")

    missing: List[str] = []
    if not contractor_id:
        missing.append("contractor_id")

    return (
        {
            "contractor_id": contractor_id,
            "hold_token": hold_token,
        },
        missing,
    )


def validate_booking_inputs(session_state: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """Collect values needed to confirm a booking."""

    slots = _slots(session_state)
    specialization_id = slots.get("specialization_id") or slots.get("specialization")
    contractor_id = slots.get("contractor_id")
    hold_token = slots.get("hold_token")
    start_iso = slots.get("scheduled_start_iso")
    scheduled_phrase = slots.get("scheduled_phrase")
    quantity = normalize_quantity(slots.get("quantity"))

    missing: List[str] = []
    for key, label in (
        (contractor_id, "contractor_id"),
        (specialization_id, "specialization_id"),
        # hold_token is optional now; do not require it
        (start_iso, "scheduled_start_iso"),
    ):
        if not key:
            missing.append(label)

    return (
        {
            "specialization_id": specialization_id,
            "contractor_id": contractor_id,
            "hold_token": hold_token,
            "start_iso": start_iso,
            "scheduled_phrase": scheduled_phrase,
            "quantity": quantity,
        },
        missing,
    )
