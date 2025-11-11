"""Deterministic booking workflow built on top of Agno Workflows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional

from agno.run.workflow import WorkflowRunOutput
from agno.workflow import Step, Workflow, StepInput, StepOutput

from app.services.contractor_service import ContractorService
from app.services.hold_service import HoldService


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


class BookingWorkflow:
    """Composable workflows for quoting, holding, and booking steps."""

    def __init__(
        self,
        *,
        contractor_service: ContractorService,
        hold_service: HoldService,
        confirm_booking_callback,
    ) -> None:
        self._contractor_service = contractor_service
        self._hold_service = hold_service
        self._confirm_booking_callback = confirm_booking_callback

        self._quote_workflow = Workflow(
            name="voice-booking-quote",
            description="Deterministic quote generation for VoiceAI",
            steps=[
                Step(name="provider_search", executor=self._provider_search_step),
                Step(name="calculate_quote", executor=self._calculate_quote_step),
            ],
        )

        self._hold_workflow = Workflow(
            name="voice-booking-hold",
            description="Create a contractor hold for VoiceAI",
            steps=[
                Step(name="create_hold", executor=self._create_hold_step),
            ],
        )

        self._booking_workflow = Workflow(
            name="voice-booking-confirmation",
            description="Confirm a booking once the user approves",
            steps=[
                Step(name="confirm_booking", executor=self._confirm_booking_step),
            ],
        )

    async def generate_quote(
        self,
        *,
        specialization_id: str,
        area: str,
        quantity: float,
        unit: str,
        session_id: str,
        trace_id: str,
        contractor_id: Optional[str] = None,
        limit: int = 5,
    ) -> QuoteWorkflowResult:
        """Run the quote workflow and normalize the response."""

        response: WorkflowRunOutput = await self._quote_workflow.arun(
            input="quote_request",
            additional_data={
                "specialization_id": specialization_id,
                "area": area,
                "limit": limit,
                "quantity": quantity,
                "unit": unit,
                "contractor_id": contractor_id,
                "trace_id": trace_id,
                "session_id": session_id,
            },
        )

        providers: List[Dict[str, Any]] = []
        selected: Optional[str] = None
        quote: Optional[Dict[str, Any]] = None
        content = response.content if response.content is not None else {}

        if isinstance(content, dict):
            providers = content.get("providers", []) or []
            selected = content.get("selected_contractor_id")
            quote = content.get("quote")
            message = content.get("message") or "I put together the latest quote for you."
        else:
            message = str(content) if content else "I put together the latest quote for you."

        return QuoteWorkflowResult(
            message=message,
            providers=providers,
            contractor_id=selected,
            quote=quote,
        )

    async def create_hold(
        self,
        *,
        contractor_id: str,
        user_id: str,
        ttl_secs: int,
        payload: Dict[str, Any],
        session_id: str,
        trace_id: str,
    ) -> HoldWorkflowResult:
        """Place a hold using the hold workflow."""

        response: WorkflowRunOutput = await self._hold_workflow.arun(
            input="hold_request",
            additional_data={
                "contractor_id": contractor_id,
                "user_id": user_id,
                "ttl_secs": ttl_secs,
                "payload": payload,
                "trace_id": trace_id,
                "session_id": session_id,
            },
        )

        data: Dict[str, Any] = {}
        content = response.content if response.content is not None else {}

        if isinstance(content, dict):
            data = content
            message = content.get("message") or "Hold response ready."
        else:
            message = str(content) if content else "Hold response ready."

        return HoldWorkflowResult(
            message=message,
            hold_token=data.get("hold_token"),
            expires_at=data.get("expires_at"),
            ok=data.get("ok", False),
        )

    async def confirm_booking(
        self,
        *,
        contractor_id: str,
        specialization_id: str,
        start_iso: str,
        end_iso: str,
        payload: Dict[str, Any],
        user_id: str,
        session_id: str,
        trace_id: str,
    ) -> BookingWorkflowResult:
        """Confirm the booking using the workflow layer."""

        response: WorkflowRunOutput = await self._booking_workflow.arun(
            input="booking_request",
            additional_data={
                "contractor_id": contractor_id,
                "specialization_id": specialization_id,
                "start_iso": start_iso,
                "end_iso": end_iso,
                "payload": payload,
                "user_id": user_id,
                "trace_id": trace_id,
                "session_id": session_id,
            },
        )

        data: Dict[str, Any] = {}
        content = response.content if response.content is not None else {}

        if isinstance(content, dict):
            data = content
            message = content.get("message") or "Booking review complete."
        else:
            message = str(content) if content else "Booking review complete."

        return BookingWorkflowResult(
            message=message,
            ok=data.get("ok", False),
            booking_ref=data.get("booking_ref"),
            booking_id=data.get("booking_id"),
            error=data.get("error"),
        )

    async def _provider_search_step(self, step_input: StepInput) -> StepOutput:
        additional = step_input.additional_data or {}
        specialization_id = additional["specialization_id"]
        area = additional["area"]
        limit = additional.get("limit", 5)
        trace_id = additional.get("trace_id", "workflow")
        session_id = additional.get("session_id", "unknown-session")

        result = await self._contractor_service.search_contractors(
            specialization_id=specialization_id,
            area=area,
            limit=limit,
            trace_id=trace_id,
            session_id=session_id,
        )

        providers: Iterable[Dict[str, Any]] = result.get("providers", []) or []
        provider_lines = self._format_providers_for_message(providers)
        cached_indicator = " (cached)" if result.get("cached") else ""

        message = (
            f"I found {len(provider_lines)} contractors for {specialization_id} in {area}{cached_indicator}."
            if provider_lines
            else (
                "I couldn't find any contractors available right now."
                " Would you like me to watch for availability or try another time?"
            )
        )

        return StepOutput(
            content={
                "message": message,
                "providers": list(provider_lines),
                "cached": result.get("cached", False),
            },
            stop=not provider_lines,
        )

    async def _calculate_quote_step(self, step_input: StepInput) -> StepOutput:
        additional = step_input.additional_data or {}
        quantity = additional.get("quantity", 2.0)
        unit = additional.get("unit", "hour")
        trace_id = additional.get("trace_id", "workflow")
        session_id = additional.get("session_id", "unknown-session")

        provider_data: Dict[str, Any] = {}
        previous_outputs = step_input.previous_step_outputs or {}
        provider_output = previous_outputs.get("provider_search") if isinstance(previous_outputs, dict) else None
        if provider_output and isinstance(getattr(provider_output, "content", None), dict):
            provider_data = provider_output.content  # type: ignore[assignment]

        providers: List[Dict[str, Any]] = provider_data.get("providers", []) or []
        contractor_id = additional.get("contractor_id")
        if not contractor_id:
            contractor_id = self._pick_provider_id(providers)

        if contractor_id is None:
            return StepOutput(
                content=(
                    "None of the contractors were available to quote right now."
                    " Please choose a different time or service."
                ),
                data={
                    "quote": None,
                    "providers": providers,
                    "selected_contractor_id": None,
                },
            )

        specialization_id = additional["specialization_id"]

        quote = await self._contractor_service.calculate_quote(
            contractor_id=contractor_id,
            specialization_id=specialization_id,
            quantity=quantity,
            unit=unit,
            trace_id=trace_id,
            session_id=session_id,
        )

        amount = quote.get("amount")
        currency = quote.get("currency", "USD")
        breakdown = quote.get("breakdown", {})
        hourly_rate = breakdown.get("hourly_rate")

        provider_label = None
        if providers:
            first_provider = providers[0]
            if isinstance(first_provider, dict):
                provider_label = first_provider.get("name")

        intro = (
            f"Here's the latest quote from {provider_label}."
            if provider_label else
            "Here's the latest quote I found."
        )

        rate_sentence = (
            f" Their hourly rate is ${hourly_rate:,.2f}."
            if hourly_rate is not None
            else ""
        )

        try:
            quantity_value = float(quantity)
        except (TypeError, ValueError):
            quantity_value = 2.0

        unit_label = unit if quantity_value == 1 else f"{unit}s"
        total_sentence = (
            f" For about {quantity_value:g} {unit_label}, the estimate comes to ${amount:,.2f} {currency}."
            if amount is not None
            else ""
        )

        closing = " Let me know if you'd like me to place a hold."

        message = f"{intro}{rate_sentence}{total_sentence}{closing}".strip()

        return StepOutput(
            content={
                "message": message,
                "quote": quote,
                "providers": providers,
                "selected_contractor_id": contractor_id,
            },
        )

    async def _create_hold_step(self, step_input: StepInput) -> StepOutput:
        additional = step_input.additional_data or {}
        contractor_id = additional["contractor_id"]
        user_id = additional["user_id"]
        ttl_secs = additional.get("ttl_secs", 120)
        payload = additional.get("payload", {})
        trace_id = additional.get("trace_id", "workflow")
        session_id = additional.get("session_id", "unknown-session")

        result = await self._hold_service.create_hold(
            contractor_id=contractor_id,
            user_id=user_id,
            payload=payload,
            ttl_secs=ttl_secs,
            trace_id=trace_id,
            session_id=session_id,
        )

        if result.get("ok"):
            expires_at = result.get("expires_at")
            if isinstance(expires_at, datetime):
                expires_at_str = expires_at.isoformat()
            else:
                expires_at_str = str(expires_at) if expires_at else None

            return StepOutput(
                content={
                    "message": "Great, I placed a hold on that contractor. It will remain reserved for a bit while we confirm the booking.",
                    "ok": True,
                    "hold_token": result.get("hold_token"),
                    "expires_at": expires_at_str,
                },
            )

        held_by = result.get("held_by")
        message = "It looks like that contractor is already held by someone else."
        if held_by:
            message += f" Currently held by user {held_by}."

        return StepOutput(
            content={
                "message": message,
                "ok": False,
                "hold_token": None,
                "expires_at": None,
            },
        )

    async def _confirm_booking_step(self, step_input: StepInput) -> StepOutput:
        additional = step_input.additional_data or {}
        contractor_id = additional["contractor_id"]
        specialization_id = additional["specialization_id"]
        start_iso = additional["start_iso"]
        end_iso = additional["end_iso"]
        payload = additional.get("payload", {})
        user_id = additional["user_id"]
        trace_id = additional.get("trace_id", "workflow")
        session_id = additional.get("session_id", "unknown-session")

        result = await self._confirm_booking_callback(
            idem_key=payload.get("idem_key") or payload.get("hold_token") or start_iso,
            user_id=user_id,
            contractor_id=contractor_id,
            specialization_id=specialization_id,
            start_ts=datetime.fromisoformat(start_iso),
            end_ts=datetime.fromisoformat(end_iso),
            payload=payload,
            trace_id=trace_id,
            session_id=session_id,
        )

        if result.get("ok"):
            message = (
                "Your booking is confirmed! Reference "
                f"{result.get('booking_ref')} — I'll send the contractor details shortly."
            )
        else:
            message = "I wasn't able to confirm the booking due to a conflict."

        return StepOutput(
            content={
                "message": message,
                "ok": result.get("ok", False),
                "booking_ref": result.get("booking_ref"),
                "booking_id": result.get("booking_id"),
                "error": result.get("error"),
            },
        )

    @staticmethod
    def _pick_provider_id(providers: Iterable[Dict[str, Any]]) -> Optional[str]:
        """Select the best contractor id from provider search results."""

        for provider in providers:
            contractor_id = provider.get("contractor_id")
            if contractor_id:
                return contractor_id
        return None

    @staticmethod
    def _format_providers_for_message(
        providers: Iterable[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Normalize provider payloads for downstream usage."""

        normalized: List[Dict[str, Any]] = []
        for provider in providers:
            normalized.append(
                {
                    "contractor_id": provider.get("contractor_id"),
                    "name": provider.get("display_name") or provider.get("name"),
                    "hourly_rate": provider.get("hourly_rate"),
                    "rating": provider.get("rating"),
                    "slots_available": provider.get("slots_available"),
                }
            )
        return normalized

    @staticmethod
    def duration_hours(start_iso: str, end_iso: Optional[str] = None, default_hours: float = 2.0) -> float:
        """Compute the duration in hours between two ISO timestamps."""

        start = datetime.fromisoformat(start_iso)
        if end_iso:
            end = datetime.fromisoformat(end_iso)
        else:
            end = start + timedelta(hours=default_hours)
        return max((end - start).total_seconds() / 3600, default_hours)
