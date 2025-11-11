"""Scenario-driven integration tests for the booking conversation flow."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from tests.integration.scenario_support import create_booking_service_for_scenario


SCENARIO_DIR = Path(__file__).resolve().parents[1] / "data" / "scenarios"
_SCENARIO_PATHS = sorted(SCENARIO_DIR.glob("*.json"))


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario_path", _SCENARIO_PATHS, ids=lambda path: path.stem)
async def test_chat_scenarios(scenario_path: Path) -> None:
    scenario = json.loads(scenario_path.read_text())

    booking_service, session_service = create_booking_service_for_scenario(scenario)

    session_id = scenario.get("session_id", "scenario-session")
    user_id = scenario.get("user_id")

    steps: List[Dict[str, Any]] = scenario.get("steps", [])
    assert steps, "Scenario must define at least one step"

    for index, step in enumerate(steps):
        transcript = step["transcript"]
        result = await booking_service.handle_chat_message(
            session_id=session_id,
            transcript=transcript,
            user_id=user_id,
            trace_id=f"scenario-{index}",
        )

        reply_text = result["reply_text"]
        for fragment in step.get("expect_contains", []):
            assert fragment in reply_text, f"Expected '{fragment}' in response: {reply_text}"

        expected_stage = step.get("expect_stage")
        if expected_stage:
            current_stage = session_service.state.get("flow_stage")
            assert current_stage == expected_stage, (
                f"Stage mismatch after step {index}: expected {expected_stage}, got {current_stage}"
            )

    final_stage_expected = scenario.get("expect_final_stage")
    if final_stage_expected:
        assert session_service.state.get("flow_stage") == final_stage_expected

    expected_slots = scenario.get("expect_final_slots", {})
    slots = session_service.state.get("slots", {})
    for slot_key, expected_value in expected_slots.items():
        assert slot_key in slots, f"Slot '{slot_key}' missing from session state"
        if expected_value == "*":
            assert slots[slot_key], f"Slot '{slot_key}' should be truthy"
        else:
            assert slots[slot_key] == expected_value
