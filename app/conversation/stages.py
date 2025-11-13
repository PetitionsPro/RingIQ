"""Conversation stage helpers for the hybrid workflow."""

from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional


class ConversationStage(str, Enum):
    """High-level stages for the booking conversation."""

    DISCOVERY = "discovery"
    QUOTE = "quote"
    HOLD = "hold"
    BOOKING = "booking"
    COMPLETE = "complete"
    CANCELLED = "cancelled"


class ConversationSubStage(str, Enum):
    """Sub-stage markers for granular flow control."""

    WELCOME = "welcome"
    COLLECTING_SLOTS = "collecting_slots"
    QUOTE_PRESENTED = "quote_presented"
    HOLD_PENDING = "hold_pending"
    HOLD_PLACED = "hold_placed"
    CONFIRMATION_PENDING = "confirmation_pending"
    BOOKING_CONFIRMED = "booking_confirmed"
    FOLLOW_UP = "follow_up"


@dataclass(slots=True)
class StageTracking:
    """Metadata describing the health of the current stage."""

    stage_changed: bool
    retries: int
    loop_count: int
    elapsed: float
    stuck: bool


_STAGE_KEY = "flow_stage"
_SUB_STAGE_KEY = "flow_sub_stage"
_META_KEY = "_stage_meta"

_LEGACY_STAGE_MAP = {
    "greeting": ConversationStage.DISCOVERY,
    "intent_identification": ConversationStage.DISCOVERY,
    "slot_filling": ConversationStage.DISCOVERY,
    "ready_to_quote": ConversationStage.DISCOVERY,
    "quote_presented": ConversationStage.QUOTE,
    "awaiting_hold_decision": ConversationStage.HOLD,
    "hold_placed": ConversationStage.HOLD,
    "awaiting_booking_confirmation": ConversationStage.BOOKING,
    "booking_confirmed": ConversationStage.COMPLETE,
    "completed": ConversationStage.COMPLETE,
}

_STAGE_TIMEOUT_SECS = 180.0
_STAGE_RETRY_LIMIT = 3
_LOOP_THRESHOLD = 3


def _now() -> float:
    return time.time()


def _meta(state: Dict[str, Any]) -> Dict[str, Any]:
    return state.setdefault(_META_KEY, {})


def _record_history(meta: Dict[str, Any], stage: ConversationStage, timestamp: float) -> None:
    history = meta.setdefault("history", [])
    history.append({"stage": stage.value, "entered_at": timestamp})
    if len(history) > 10:
        del history[:-10]


def _legacy_to_stage(raw: str) -> ConversationStage:
    if raw in ConversationStage._value2member_map_:
        return ConversationStage(raw)
    return _LEGACY_STAGE_MAP.get(raw, ConversationStage.DISCOVERY)


def get_stage(state: Dict[str, Any]) -> ConversationStage:
    """Return the current conversation stage for the session state."""

    raw_stage = state.get(_STAGE_KEY)
    if not raw_stage:
        return ConversationStage.DISCOVERY
    return _legacy_to_stage(str(raw_stage))


def get_sub_stage(state: Dict[str, Any]) -> Optional[ConversationSubStage]:
    """Return the current conversation sub-stage if present."""

    raw = state.get(_SUB_STAGE_KEY)
    if raw is None:
        return None
    try:
        return ConversationSubStage(str(raw))
    except ValueError:
        return None


def set_stage(
    state: Dict[str, Any],
    stage: ConversationStage,
    *,
    sub_stage: Optional[ConversationSubStage] = None,
) -> StageTracking:
    """Persist a new stage and reset tracking metadata."""

    state[_STAGE_KEY] = stage.value
    if sub_stage is not None:
        state[_SUB_STAGE_KEY] = sub_stage.value

    meta = _meta(state)
    timestamp = _now()
    meta["current"] = stage.value
    meta["entered_at"] = timestamp
    meta["retries"] = 0
    meta["loop_counts"] = {}
    meta.pop("stuck_reason", None)
    _record_history(meta, stage, timestamp)

    return StageTracking(
        stage_changed=True,
        retries=0,
        loop_count=0,
        elapsed=0.0,
        stuck=False,
    )


def set_sub_stage(
    state: Dict[str, Any], sub_stage: Optional[ConversationSubStage]
) -> None:
    """Update the conversation sub-stage, resetting retry counters on change."""
    current_sub_stage = get_sub_stage(state)
    if sub_stage == current_sub_stage:
        return

    if sub_stage is None:
        state.pop(_SUB_STAGE_KEY, None)
    else:
        state[_SUB_STAGE_KEY] = sub_stage.value

    # Reset retry counters because a sub-stage change indicates progress.
    meta = _meta(state)
    meta["retries"] = 0
    meta["loop_counts"] = {}


def mark_stage_retry(
    state: Dict[str, Any],
    stage: ConversationStage,
    *,
    intent: Optional[str] = None,
    retry_limit: int = _STAGE_RETRY_LIMIT,
    loop_threshold: int = _LOOP_THRESHOLD,
    timeout_secs: float = _STAGE_TIMEOUT_SECS,
) -> StageTracking:
    """Increment retry counters for the current stage and detect loops."""

    meta = _meta(state)
    timestamp = _now()
    entered_at = meta.get("entered_at", timestamp)

    retries = int(meta.get("retries", 0)) + 1
    meta["retries"] = retries

    loop_counts = meta.setdefault("loop_counts", {})
    loop_count = 0
    if intent:
        key = f"{stage.value}:{intent}"
        loop_count = int(loop_counts.get(key, 0)) + 1
        loop_counts[key] = loop_count

    elapsed = float(timestamp - entered_at)
    stuck = retries >= retry_limit or loop_count >= loop_threshold or elapsed >= timeout_secs
    if stuck and "stuck_reason" not in meta:
        meta["stuck_reason"] = {
            "retries": retries,
            "loop_count": loop_count,
            "elapsed": elapsed,
            "intent": intent,
        }

    return StageTracking(
        stage_changed=False,
        retries=retries,
        loop_count=loop_count,
        elapsed=elapsed,
        stuck=stuck,
    )


def clear_stage_meta(state: Dict[str, Any]) -> None:
    """Remove stage metadata, typically after resetting the session."""

    state.pop(_META_KEY, None)
    state.pop(_SUB_STAGE_KEY, None)


def get_stage_history(state: Dict[str, Any]) -> list[Dict[str, Any]]:
    """Return stage transition history stored for the session."""

    meta = state.get(_META_KEY) or {}
    return list(meta.get("history", []))


def get_last_prompt(state: Dict[str, Any]) -> Optional[str]:
    meta = state.get(_META_KEY) or {}
    return meta.get("last_prompt")


def set_last_prompt(state: Dict[str, Any], prompt: str) -> None:
    meta = _meta(state)
    meta["last_prompt"] = prompt


def stage_changed(prev: ConversationStage, new: ConversationStage) -> bool:
    """Utility to check whether the stage transitioned."""

    return prev != new

