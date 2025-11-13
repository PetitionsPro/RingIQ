"""Helper objects for scenario-driven booking tests and scripts."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from app.conversation import stages as stage_utils
from app.conversation.stages import ConversationStage, ConversationSubStage
from app.services.booking_service import BookingService
from app.services.intent_service import IntentService


class _AsyncContext:
    async def __aenter__(self) -> "_AsyncContext":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


class _DummyDB:
    def transaction(self) -> _AsyncContext:
        return _AsyncContext()


class ScenarioBookingRepo:
    def __init__(self) -> None:
        self.db = _DummyDB()
        self.bookings: List[Dict[str, Any]] = []

    async def create_booking(self, data: Dict[str, Any]) -> Dict[str, Any]:
        booking_record = {"id": data.get("booking_ref", "booking-id"), **data}
        self.bookings.append(booking_record)
        return booking_record


class ScenarioHoldRepo:
    def __init__(self) -> None:
        self.updated: List[Dict[str, str]] = []

    async def update_status(self, hold_token: str, status: str) -> bool:
        self.updated.append({"hold_token": hold_token, "status": status})
        return True


class ScenarioContractorRepo:
    def __init__(self, contractors: Dict[str, Any]) -> None:
        quote = contractors.get("quote", {})
        breakdown = quote.get("breakdown", {})
        self.hourly_rate = breakdown.get("hourly_rate", 100.0)

    async def get_hourly_rate(self, contractor_id: str, specialization_id: str) -> float:
        return float(self.hourly_rate)


class ScenarioIdempotencyRepo:
    def __init__(self) -> None:
        self._store: Dict[str, Dict[str, Any]] = {}

    async def get_cached_response(self, idem_key: str) -> Optional[Dict[str, Any]]:
        return self._store.get(idem_key)

    async def store_response(self, idem_key: str, response: Dict[str, Any]) -> None:
        self._store[idem_key] = {"response": response}


class ScenarioAuditRepo:
    def __init__(self) -> None:
        self.logs: List[Dict[str, Any]] = []

    async def create_audit_log(
        self,
        trace_id: str,
        session_id: str,
        event_type: str,
        payload: Dict[str, Any],
    ) -> None:
        self.logs.append(
            {
                "trace_id": trace_id,
                "session_id": session_id,
                "event_type": event_type,
                "payload": payload,
            }
        )


class MemoryRedis:
    def __init__(self) -> None:
        self._store: Dict[str, Any] = {}

    async def set(
        self,
        key: str,
        value: Any,
        *,
        nx: bool = False,
        px: Optional[int] = None,
        ex: Optional[int] = None,
    ) -> bool:
        if nx and key in self._store:
            return False
        self._store[key] = value
        return True

    async def eval(self, script: str, numkeys: int, key: str, owner: str) -> int:
        if self._store.get(key) == owner:
            self._store.pop(key, None)
            return 1
        return 0


class MemorySessionService:
    def __init__(self) -> None:
        self.state: Dict[str, Any] = {}
        self.saved_snapshots: List[Dict[str, Any]] = []

    async def load_session_state(self, session_id: str) -> Dict[str, Any]:
        return self.state.copy()

    async def save_session_state(self, session_id: str, state: Dict[str, Any]) -> None:
        self.state = state.copy()
        self.saved_snapshots.append(self.state)

    def apply_slot_updates(self, session_state: Dict[str, Any], slots: Dict[str, Any]) -> Dict[str, Any]:
        updated = session_state.copy()
        merged_slots = updated.get("slots", {}).copy()
        merged_slots.update(slots)
        updated["slots"] = merged_slots
        return updated

    def update_stage(
        self,
        session_state: Dict[str, Any],
        stage: ConversationStage,
        *,
        sub_stage: Optional[ConversationSubStage] = None,
    ):
        return stage_utils.set_stage(session_state, stage, sub_stage=sub_stage)

    def mark_stage_retry(
        self,
        session_state: Dict[str, Any],
        stage: ConversationStage,
        *,
        intent: Optional[str] = None,
    ):
        return stage_utils.mark_stage_retry(session_state, stage, intent=intent)

    def record_prompt(self, session_state: Dict[str, Any], prompt: str) -> None:
        stage_utils.set_last_prompt(session_state, prompt)

    def last_prompt(self, session_state: Dict[str, Any]) -> Optional[str]:
        return stage_utils.get_last_prompt(session_state)


class ScenarioContractorService:
    def __init__(self, contractors: Dict[str, Any]) -> None:
        self.providers = contractors.get("providers", [])
        self.quote = contractors.get("quote", {})
        self.calls: List[str] = []

    async def search_contractors(
        self,
        *,
        specialization_id: str,
        area: str,
        limit: int,
        trace_id: str,
        session_id: str,
    ) -> Dict[str, Any]:
        self.calls.append("search_contractors")
        return {"providers": self.providers, "cached": False}

    async def calculate_quote(
        self,
        *,
        contractor_id: str,
        specialization_id: str,
        quantity: float,
        unit: str,
        trace_id: str,
        session_id: str,
    ) -> Dict[str, Any]:
        self.calls.append("calculate_quote")
        return self.quote


class ScenarioHoldService:
    def __init__(self, hold: Dict[str, Any]) -> None:
        self.hold = hold
        self.calls: List[str] = []

    async def create_hold(
        self,
        *,
        contractor_id: str,
        user_id: str,
        payload: Dict[str, Any],
        ttl_secs: int,
        trace_id: str,
        session_id: str,
    ) -> Dict[str, Any]:
        self.calls.append("create_hold")
        return self.hold


def create_booking_service_for_scenario(
    scenario: Dict[str, Any]
) -> Tuple[BookingService, MemorySessionService]:
    session_service = MemorySessionService()
    contractor_service = ScenarioContractorService(scenario.get("contractors", {}))
    hold_service = ScenarioHoldService(scenario.get("hold", {}))

    booking_service = BookingService(
        booking_repo=ScenarioBookingRepo(),
        hold_repo=ScenarioHoldRepo(),
        contractor_repo=ScenarioContractorRepo(scenario.get("contractors", {})),
        idempotency_repo=ScenarioIdempotencyRepo(),
        audit_repo=ScenarioAuditRepo(),
        redis=MemoryRedis(),
        session_service=session_service,
        intent_service=IntentService(),
        contractor_service=contractor_service,
        hold_service=hold_service,
    )

    return booking_service, session_service
