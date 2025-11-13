"""Workflow step to calculate a contractor quote."""

from __future__ import annotations

from typing import Any, Dict, List

from agno.workflow import Step, StepInput, StepOutput

from app.services.contractor_service import ContractorService
from app.workflows.utils import pick_provider_id


def make_calculate_quote_step(contractor_service: ContractorService) -> Step:
    """Create the quote calculation step executor."""

    async def _execute(step_input: StepInput) -> StepOutput:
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
        contractor_id = additional.get("contractor_id") or pick_provider_id(providers)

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

        quote = await contractor_service.calculate_quote(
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

        provider_label = providers[0].get("name") if providers else None

        intro = (
            f"Here's the latest quote from {provider_label}."
            if provider_label
            else "Here's the latest quote I found."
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

        closing = " Would you like me to book it? What day and time should I schedule it?"
        message = f"{intro}{rate_sentence}{total_sentence}{closing}".strip()

        return StepOutput(
            content={
                "message": message,
                "quote": quote,
                "providers": providers,
                "selected_contractor_id": contractor_id,
            },
        )

    return Step(name="calculate_quote", executor=_execute)
