"""Deterministic booking workflow built on top of Agno Workflows."""

from __future__ import annotations

from typing import Any, Dict, Optional

from agno.run.workflow import WorkflowRunOutput
from agno.workflow import Workflow

from app.services.contractor_service import ContractorService
from app.services.hold_service import HoldService
from app.workflows.config import BookingWorkflowConfig
from app.workflows.models import (
    BookingWorkflowResult,
    HoldWorkflowResult,
    QuoteWorkflowResult,
)
from app.workflows.steps.calculate_quote import make_calculate_quote_step
from app.workflows.steps.confirm_booking import make_confirm_booking_step
from app.workflows.steps.create_hold import make_create_hold_step
from app.workflows.steps.provider_search import make_provider_search_step
from app.workflows.utils import duration_hours


class BookingWorkflow:
    """Composable workflows for quoting, holding, and booking steps."""

    duration_hours = staticmethod(duration_hours)

    def __init__(
        self,
        *,
        contractor_service: ContractorService,
        hold_service: HoldService,
        confirm_booking_callback,
    ) -> None:
        self._config = BookingWorkflowConfig(
            contractor_service=contractor_service,
            hold_service=hold_service,
            confirm_booking_callback=confirm_booking_callback,
        )

        self._quote_workflow = Workflow(
            name="voice-booking-quote",
            description="Deterministic quote generation for VoiceAI",
            steps=[
                make_provider_search_step(self._config.contractor_service),
                make_calculate_quote_step(self._config.contractor_service),
            ],
        )

        self._hold_workflow = Workflow(
            name="voice-booking-hold",
            description="Create a contractor hold for VoiceAI",
            steps=[
                make_create_hold_step(self._config.hold_service),
            ],
        )

        self._booking_workflow = Workflow(
            name="voice-booking-confirmation",
            description="Confirm a booking once the user approves",
            steps=[
                make_confirm_booking_step(self._config.confirm_booking_callback),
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

        providers: list[Dict[str, Any]] = []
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
