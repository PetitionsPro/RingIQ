"""Workflow step to search for contractors."""

from __future__ import annotations

from typing import Iterable, Dict

from agno.workflow import Step, StepInput, StepOutput

from app.services.contractor_service import ContractorService
from app.workflows.utils import format_providers_for_message


def make_provider_search_step(contractor_service: ContractorService) -> Step:
    """Create the provider search step executor."""

    async def _execute(step_input: StepInput) -> StepOutput:
        additional = step_input.additional_data or {}
        specialization_id = additional["specialization_id"]
        area = additional["area"]
        limit = additional.get("limit", 5)
        trace_id = additional.get("trace_id", "workflow")
        session_id = additional.get("session_id", "unknown-session")

        result = await contractor_service.search_contractors(
            specialization_id=specialization_id,
            area=area,
            limit=limit,
            trace_id=trace_id,
            session_id=session_id,
        )

        providers_raw: Iterable[Dict[str, object]] = result.get("providers", []) or []
        providers = format_providers_for_message(providers_raw)
        cached_indicator = " (cached)" if result.get("cached") else ""

        message = (
            f"I found {len(providers)} contractors for {specialization_id} in {area}{cached_indicator}."
            if providers
            else (
                "I couldn't find any contractors available right now."
                " Would you like me to watch for availability or try another time?"
            )
        )

        return StepOutput(
            content={
                "message": message,
                "providers": providers,
                "cached": result.get("cached", False),
            },
            stop=not providers,
        )

    return Step(name="provider_search", executor=_execute)
