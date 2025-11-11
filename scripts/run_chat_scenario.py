"""Replay scenario JSON files and print full assistant responses."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.integration.scenario_support import create_booking_service_for_scenario  # noqa: E402


async def _play_scenario(path: Path) -> None:
    scenario = json.loads(path.read_text())
    booking_service, session_service = create_booking_service_for_scenario(scenario)

    session_id = scenario.get("session_id", f"scenario-{path.stem}")
    user_id = scenario.get("user_id")
    steps: List[Dict[str, Any]] = scenario.get("steps", [])

    if not steps:
        print(f"\n{path}: no steps defined")
        return

    print(f"\n=== Scenario: {path} ===")
    for index, step in enumerate(steps, 1):
        transcript = step["transcript"]
        print(f"\nStep {index}")
        print(f"User      > {transcript}")

        result = await booking_service.handle_chat_message(
            session_id=session_id,
            transcript=transcript,
            user_id=user_id,
            trace_id=f"preview-{index}",
        )

        reply_text = result.get("reply_text", "")
        stage = session_service.state.get("flow_stage")
        print(f"Assistant > {reply_text}")
        print(f"Stage     > {stage or 'unknown'}")

    final_slots = session_service.state.get("slots", {})
    if final_slots:
        print("\nSlots     > ")
        for key, value in final_slots.items():
            print(f"  - {key}: {value}")
    else:
        print("\nSlots     > none")


async def _run(paths: Iterable[Path]) -> None:
    for path in paths:
        await _play_scenario(path)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Replay booking chat scenarios")
    parser.add_argument(
        "scenarios",
        nargs="+",
        type=Path,
        help="Path(s) to scenario JSON files",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    asyncio.run(_run(args.scenarios))


if __name__ == "__main__":
    main()
