"""Configuration objects for booking workflows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Awaitable, Callable, Dict, Any

from app.services.contractor_service import ContractorService
from app.services.hold_service import HoldService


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


@dataclass(slots=True)
class BookingWorkflowConfig:
    """Container for booking workflow dependencies and defaults."""

    contractor_service: ContractorService
    hold_service: HoldService
    confirm_booking_callback: ConfirmBookingCallable
    default_provider_limit: int = 5
