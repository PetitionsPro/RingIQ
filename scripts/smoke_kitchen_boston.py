"""Smoke check: Kitchen remodeling in Boston flow (quote -> schedule -> confirm).

This script exercises the conversational flow without relying on the
full test suite. It uses the in-memory scenario harness to avoid
real Redis/Postgres dependencies.
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List
from pathlib import Path
import sys

# Ensure project root is on sys.path so we can import the scenario harness
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.integration.scenario_support import create_booking_service_for_scenario


SCENARIO: Dict[str, Any] = {
    "session_id": "smoke-kitchen-boston",
    "user_id": "11111111-1111-1111-1111-111111111111",
    "contractors": {
        "providers": [
            {
                "contractor_id": "provider-1",
                "name": "Sophia Martinez",
                "company_name": "Boston Kitchen Pros",
                "specializations": ["kitchen-remodeling"],
                "area": "Boston",
            }
        ],
        "quote": {
            "amount": 480.0,
            "currency": "USD",
            "breakdown": {
                "hourly_rate": 120.0,
            },
        },
    },
    # Hold is optional in the simplified flow; keep structure present for completeness
    "hold": {
        "ok": True,
        "hold_token": "HOLD-ABC123",
        "expires_at": "2099-01-01T00:00:00Z",
        "message": "Hold placed (not required in simplified flow).",
    },
}

STEPS: List[str] = [
    "Hi",
    "I need kitchen remodeling in Boston.",
    "Book it for tomorrow at 10am.",
    "Confirm",
]


async def main() -> None:
    booking_service, session_service = create_booking_service_for_scenario(SCENARIO)

    for i, transcript in enumerate(STEPS, 1):
        result = await booking_service.handle_chat_message(
            session_id=SCENARIO["session_id"],
            transcript=transcript,
            user_id=SCENARIO["user_id"],
            trace_id=f"smoke-{i}",
        )
        reply = result.get("reply_text")
        stage = session_service.state.get("flow_stage")
        sub_stage = session_service.state.get("flow_sub_stage")
        print(f"\nStep {i}")
        print(f"User      > {transcript}")
        print(f"Assistant > {reply}")
        print(f"Stage     > {stage or 'unknown'} | Sub-stage > {sub_stage or 'none'}")

    slots = session_service.state.get("slots", {})
    print("\nFinal Slots:")
    for k, v in slots.items():
        print(f"  - {k}: {v}")


if __name__ == "__main__":
    asyncio.run(main())
