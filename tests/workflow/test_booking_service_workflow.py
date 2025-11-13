from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pytest

from app.conversation import stages as stage_utils
from app.conversation.stages import ConversationStage, ConversationSubStage
from app.services.booking_service import BookingService
from app.services.intent_service import IntentResult
from app.workflows.booking_workflow import (
    BookingWorkflowResult,
    HoldWorkflowResult,
    QuoteWorkflowResult,
)


class DummyAsyncContext:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class DummyDB:
    async def transaction(self):
        return DummyAsyncContext()


class DummyBookingRepo:
    def __init__(self):
        self.db = DummyDB()

    async def create_booking(self, data: Dict[str, Any]):
        return {"id": data.get("booking_ref", "booking-id")}


class DummyHoldRepo:
    async def update_status(self, hold_token: str, status: str):
        return True


class DummyContractorRepo:
    async def get_hourly_rate(self, contractor_id: str, specialization_id: str):
        return 100


class DummyIdempotencyRepo:
    def __init__(self):
        self._store: Dict[str, Dict[str, Any]] = {}

    async def get_cached_response(self, idem_key: str):
        return self._store.get(idem_key)

    async def store_response(self, idem_key: str, response: Dict[str, Any]):
        self._store[idem_key] = {"response": response}


class DummyAuditRepo:
    def __init__(self):
        self.logs: List[Dict[str, Any]] = []

    async def create_audit_log(self, trace_id: str, session_id: str, event_type: str, payload: Dict[str, Any]):
        self.logs.append(
            {
                "trace_id": trace_id,
                "session_id": session_id,
                "event_type": event_type,
                "payload": payload,
            }
        )


class FakeRedis:
    def __init__(self):
        self.store: Dict[str, Any] = {}

    async def set(self, key: str, value: Any, nx: bool = False, px: Optional[int] = None, ex: Optional[int] = None):
        if nx and key in self.store:
            return None
        self.store[key] = value
        return True

    async def eval(self, script: str, numkeys: int, key: str, owner: str):
        if self.store.get(key) == owner:
            del self.store[key]
            return 1
        return 0

    async def get(self, key: str):
        return self.store.get(key)

    async def delete(self, key: str):
        return 1 if self.store.pop(key, None) is not None else 0


class FakeSessionService:
    def __init__(self, initial_state: Optional[Dict[str, Any]] = None):
        self.state: Dict[str, Any] = initial_state.copy() if initial_state else {}
        self.saved_states: List[Dict[str, Any]] = []

    async def load_session_state(self, session_id: str) -> Dict[str, Any]:
        return self.state.copy()

    async def save_session_state(self, session_id: str, state: Dict[str, Any]):
        self.state = state.copy()
        self.saved_states.append(self.state)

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


class FakeIntentService:
    def __init__(self, result: IntentResult, missing: Optional[Dict[str, List[str]]] = None, questions: Optional[Dict[str, str]] = None):
        self.result = result
        self.missing = missing or {}
        self.questions = questions or {}

    async def detect_intent_and_slots(self, transcript: str, session_state: Dict[str, Any]) -> IntentResult:
        return self.result

    def missing_slots_for_intent(self, intent: str, session_state: Dict[str, Any]) -> List[str]:
        return self.missing.get(intent, [])

    def generate_clarifying_question(self, missing_slots: List[str]) -> str:
        if not missing_slots:
            return ""
        return self.questions.get(missing_slots[0], f"Please provide {missing_slots[0]}")


class FakeContractorService:
    pass


class FakeHoldService:
    pass


@dataclass
class FakeWorkflow:
    quote_result: QuoteWorkflowResult
    hold_result: HoldWorkflowResult
    booking_result: BookingWorkflowResult
    calls: List[str]

    async def generate_quote(self, **_: Any) -> QuoteWorkflowResult:
        self.calls.append("generate_quote")
        return self.quote_result

    async def create_hold(self, **_: Any) -> HoldWorkflowResult:
        self.calls.append("create_hold")
        return self.hold_result

    async def confirm_booking(self, **_: Any) -> BookingWorkflowResult:
        self.calls.append("confirm_booking")
        return self.booking_result


def build_service(
    *,
    session_service: FakeSessionService,
    intent_service: FakeIntentService,
    workflow: FakeWorkflow,
    audit_repo: Optional[DummyAuditRepo] = None,
) -> BookingService:
    service = BookingService(
        booking_repo=DummyBookingRepo(),
        hold_repo=DummyHoldRepo(),
        contractor_repo=DummyContractorRepo(),
        idempotency_repo=DummyIdempotencyRepo(),
        audit_repo=audit_repo or DummyAuditRepo(),
        redis=FakeRedis(),
        session_service=session_service,
        intent_service=intent_service,
        contractor_service=FakeContractorService(),
        hold_service=FakeHoldService(),
    )
    service.booking_workflow = workflow
    return service


@pytest.mark.asyncio
async def test_initial_turn_advances_to_quote_stage():
    session_service = FakeSessionService()
    intent_result = IntentResult(
        intent="search",
        slots={"specialization_id": "plumbing", "area": "Austin"},
        confidence=0.9,
    )
    intent_service = FakeIntentService(intent_result)
    workflow = FakeWorkflow(
        quote_result=QuoteWorkflowResult(
            message="Quote ready",
            providers=[{"contractor_id": "contractor-1"}],
            contractor_id="contractor-1",
            quote={"amount": 200},
        ),
        hold_result=HoldWorkflowResult(message="Hold created", hold_token="h1", expires_at="", ok=True),
        booking_result=BookingWorkflowResult(message="Booked", ok=True, booking_ref="BR-1", booking_id="1", error=None),
        calls=[],
    )
    service = build_service(
        session_service=session_service,
        intent_service=intent_service,
        workflow=workflow,
    )

    response = await service.handle_chat_message(
        session_id="session-1",
        transcript="I need a plumber in Austin",
        user_id="user-1",
        trace_id="trace-1",
    )

    assert "Hi there" in response["reply_text"]
    assert "Quote ready" in response["reply_text"]
    assert session_service.state["flow_stage"] == ConversationStage.QUOTE.value
    assert session_service.state["slots"]["contractor_id"] == "contractor-1"
    assert "generate_quote" in workflow.calls


@pytest.mark.asyncio
async def test_hold_request_places_hold_and_updates_stage():
    initial_state = {
        "flow_stage": ConversationStage.QUOTE.value,
        "slots": {"contractor_id": "contractor-1"},
        "providers": [{"contractor_id": "contractor-1"}],
    }
    session_service = FakeSessionService(initial_state)
    intent_result = IntentResult(intent="hold", slots={}, confidence=0.8)
    intent_service = FakeIntentService(intent_result, missing={"hold": []})
    workflow = FakeWorkflow(
        quote_result=QuoteWorkflowResult(message="", providers=[], contractor_id=None, quote=None),
        hold_result=HoldWorkflowResult(message="Hold in place", hold_token="token-1", expires_at="2030-01-01T00:00:00", ok=True),
        booking_result=BookingWorkflowResult(message="Booked", ok=True, booking_ref="BR-1", booking_id="1", error=None),
        calls=[],
    )
    service = build_service(
        session_service=session_service,
        intent_service=intent_service,
        workflow=workflow,
    )

    response = await service.handle_chat_message(
        session_id="session-2",
        transcript="Please hold that contractor",
        user_id="user-2",
        trace_id="trace-2",
    )

    assert "Hold in place" in response["reply_text"]
    assert session_service.state["flow_stage"] == ConversationStage.HOLD.value
    assert session_service.state["slots"]["hold_token"] == "token-1"
    assert "create_hold" in workflow.calls


@pytest.mark.asyncio
async def test_confirmation_turn_confirms_booking():
    initial_state = {
        "flow_stage": ConversationStage.HOLD.value,
        "slots": {
            "contractor_id": "contractor-1",
            "specialization_id": "plumbing",
            "hold_token": "token-1",
            "scheduled_start_iso": "2025-11-12T10:00:00",
            "quantity": 2,
        },
    }
    session_service = FakeSessionService(initial_state)
    intent_result = IntentResult(intent="confirmation", slots={}, confidence=0.95)
    intent_service = FakeIntentService(intent_result)
    workflow = FakeWorkflow(
        quote_result=QuoteWorkflowResult(message="", providers=[], contractor_id=None, quote=None),
        hold_result=HoldWorkflowResult(message="", hold_token=None, expires_at=None, ok=False),
        booking_result=BookingWorkflowResult(
            message="Booking confirmed",
            ok=True,
            booking_ref="BR-ABC",
            booking_id="42",
            error=None,
        ),
        calls=[],
    )
    service = build_service(
        session_service=session_service,
        intent_service=intent_service,
        workflow=workflow,
    )

    response = await service.handle_chat_message(
        session_id="session-3",
        transcript="Please confirm the booking",
        user_id="user-3",
        trace_id="trace-3",
    )

    assert "Booking confirmed" in response["reply_text"]
    assert session_service.state["flow_stage"] == ConversationStage.COMPLETE.value
    assert session_service.state["slots"]["booking_ref"] == "BR-ABC"
    assert "confirm_booking" in workflow.calls
