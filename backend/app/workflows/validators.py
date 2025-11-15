"""Validation helpers for workflow inputs."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple


def _slots(session_state: Dict[str, Any]) -> Dict[str, Any]:
    return session_state.get("slots", {})


def normalize_specialization(value: Any) -> str | None:
    """Convert specialization to canonical database ID.
    
    Handles various formats:
    - "plumbing" → "plumbing"
    - "plumber" → "plumbing"
    - "kitchen" → "kitchen-remodeling"
    - "painting" → "indoor-painting"
    
    Returns None if value is invalid or cannot be mapped.
    """
    if not value:
        return None
    
    # Specialization mapping (must match database IDs)
    spec_map = {
        # Trades
        "plumbing": "plumbing",
        "plumber": "plumbing",
        "electrical": "electrical",
        "electrician": "electrical",
        
        # Remodeling
        "kitchen-remodeling": "kitchen-remodeling",
        "kitchen remodeling": "kitchen-remodeling",
        "kitchen": "kitchen-remodeling",
        
        "bathroom-remodeling": "bathroom-remodeling",
        "bathroom remodeling": "bathroom-remodeling",
        "bathroom": "bathroom-remodeling",
        
        "basement-finishing": "basement-finishing",
        "basement finishing": "basement-finishing",
        "basement": "basement-finishing",
        
        "flip-rehab": "flip-rehab",
        "flip": "flip-rehab",
        "rehab": "flip-rehab",
        
        # Exterior
        "exterior-work": "exterior-work",
        "exterior work": "exterior-work",
        "exterior": "exterior-work",
        
        "roofing": "roofing",
        "roof": "roofing",
        
        "deck-building": "deck-building",
        "deck building": "deck-building",
        "deck": "deck-building",
        
        "stone-veneer": "stone-veneer",
        "stone veneer": "stone-veneer",
        
        # Interior
        "indoor-painting": "indoor-painting",
        "painting": "indoor-painting",
        "paint": "indoor-painting",
        
        "flooring": "flooring",
        "floor": "flooring",
    }
    
    # Normalize input
    normalized = str(value).lower().strip()
    
    # Try exact match first
    if normalized in spec_map:
        return spec_map[normalized]
    
    # Try substring match
    for key, canonical_id in spec_map.items():
        if key in normalized or normalized in key:
            return canonical_id
    
    # Return None if no match found
    return None


def normalize_area(value: Any) -> str | None:
    """Normalize area/location to match contractor locations.
    
    Handles various formats:
    - "austin" → "Austin"
    - "Austin, TX" → "Austin"
    - "downtown austin" → "Austin"
    
    Returns None if value is invalid.
    """
    if not value:
        return None
    
    # Valid locations from database
    location_map = {
        "austin": "Austin",
        "san antonio": "San Antonio",
        "new york": "New York",
        "nyc": "New York",
        "chicago": "Chicago",
        "seattle": "Seattle",
        "denver": "Denver",
        "miami": "Miami",
        "boston": "Boston",
        "phoenix": "Phoenix",
    }
    
    # Normalize input
    normalized = str(value).lower().strip()
    # Remove common suffixes
    normalized = normalized.replace(", tx", "").replace(", texas", "")
    normalized = normalized.replace(", ny", "").replace(", new york", "")
    normalized = normalized.replace(", il", "").replace(", illinois", "")
    normalized = normalized.replace(", wa", "").replace(", washington", "")
    normalized = normalized.replace(", co", "").replace(", colorado", "")
    normalized = normalized.replace(", az", "").replace(", arizona", "")
    normalized = normalized.replace(", fl", "").replace(", florida", "")
    normalized = normalized.replace(", ma", "").replace(", massachusetts", "")
    normalized = normalized.strip()
    
    # Try exact match
    if normalized in location_map:
        return location_map[normalized]
    
    # Try substring match (e.g., "downtown austin" → "austin")
    for key, canonical_name in location_map.items():
        if key in normalized:
            return canonical_name
    
    # Return original value if no match (might be a nearby area)
    return str(value).strip().title()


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
    """Collect and validate inputs required for quote generation.
    
    Normalizes specialization and area to match database values.
    """
    slots = _slots(session_state)
    
    # Normalize specialization to canonical database ID
    raw_spec = slots.get("specialization_id") or slots.get("specialization")
    specialization_id = normalize_specialization(raw_spec)
    
    # Normalize area to match contractor locations
    raw_area = slots.get("area")
    area = normalize_area(raw_area)
    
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
    """Collect values needed to confirm a booking.
    
    Normalizes specialization to match database values.
    """
    slots = _slots(session_state)
    
    # Normalize specialization to canonical database ID
    raw_spec = slots.get("specialization_id") or slots.get("specialization")
    specialization_id = normalize_specialization(raw_spec)
    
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
