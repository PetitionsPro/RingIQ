"""Conversation stage constants and helpers for deterministic workflow."""

from enum import Enum
from typing import Any, Dict


class ConversationStage(str, Enum):
    """Ordered stages for the booking conversation flow."""

    GREETING = "greeting"
    INTENT_IDENTIFICATION = "intent_identification"
    SLOT_FILLING = "slot_filling"
    READY_TO_QUOTE = "ready_to_quote"
    QUOTE_PRESENTED = "quote_presented"
    AWAITING_HOLD_DECISION = "awaiting_hold_decision"
    HOLD_PLACED = "hold_placed"
    AWAITING_BOOKING_CONFIRMATION = "awaiting_booking_confirmation"
    BOOKING_CONFIRMED = "booking_confirmed"
    COMPLETED = "completed"


_STAGE_KEY = "flow_stage"


def get_stage(state: Dict[str, Any]) -> ConversationStage:
    """Return the current conversation stage for the session state."""

    raw_stage = state.get(_STAGE_KEY, ConversationStage.GREETING.value)
    try:
        return ConversationStage(raw_stage)
    except ValueError:
        return ConversationStage.GREETING


def set_stage(state: Dict[str, Any], stage: ConversationStage) -> None:
    """Persist the current stage into the session state."""

    state[_STAGE_KEY] = stage.value


def stage_changed(prev: ConversationStage, new: ConversationStage) -> bool:
    """Utility to check whether the stage transitioned."""

    return prev != new
