"""Value objects returned by booking workflow executions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass(slots=True)
class QuoteWorkflowResult:
    """Aggregated result when generating a quote via the workflow."""

    message: str
    providers: List[Dict[str, Any]]
    contractor_id: Optional[str]
    quote: Optional[Dict[str, Any]]


@dataclass(slots=True)
class HoldWorkflowResult:
    """Result payload when placing a hold."""

    message: str
    hold_token: Optional[str]
    expires_at: Optional[str]
    ok: bool


@dataclass(slots=True)
class BookingWorkflowResult:
    """Result payload when confirming a booking."""

    message: str
    ok: bool
    booking_ref: Optional[str]
    booking_id: Optional[str]
    error: Optional[str]
