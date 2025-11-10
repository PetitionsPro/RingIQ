"""Service wrapper around the Agno booking agent."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from agno.agent import Agent

try:  # pragma: no cover - compatibility bridge across agno versions
    from agno.agent import RunOutput as AgentRunOutput
except ImportError:  # pragma: no cover - legacy fallback for older agno
    from agno.agent import RunResponse as AgentRunOutput  # type: ignore

from app.agent.tools.datetime_tool import build_current_datetime_payload
from app.repositories.audit_repository import AuditRepository
from app.services.session_service import SessionService
from app.config import settings


logger = logging.getLogger(__name__)

if TYPE_CHECKING:  # pragma: no cover - typing only imports
    from app.services.booking_service import BookingService
    from app.services.contractor_service import ContractorService
    from app.services.hold_service import HoldService


@dataclass(slots=True)
class AgentRunResult:
    """Return object for agent executions."""

    reply_text: str
    session_state: Dict[str, Any]
    run_output: AgentRunOutput


class AgentService:
    """Coordinates execution of the booking agent with shared dependencies."""

    def __init__(
        self,
        agent: Agent,
        contractor_service: "ContractorService",
        hold_service: "HoldService",
        booking_service: "BookingService",
        session_service: SessionService,
        audit_repo: AuditRepository,
    ) -> None:
        self.agent = agent
        self.session_service = session_service
        self.audit_repo = audit_repo
        self.base_dependencies: Dict[str, Any] = {
            "contractor_service": contractor_service,
            "hold_service": hold_service,
            "booking_service": booking_service,
            "hold_ttl_secs": settings.HOLD_TTL_SECS,
        }

    async def run_chat(
        self,
        *,
        transcript: str,
        session_id: str,
        user_id: Optional[str],
        trace_id: str,
    ) -> AgentRunResult:
        """Execute the agent turn for the provided transcript."""

        prior_state = await self.session_service.load_session_state(session_id) or {}
        self._ensure_datetime_reference(prior_state)
        dependencies = {**self.base_dependencies, "trace_id": trace_id}

        run_output = await self.agent.arun(
            transcript.strip(),
            session_id=session_id,
            user_id=user_id or "anonymous_user",
            dependencies=dependencies,
            session_state=prior_state or None,
        )

        reply_text = (run_output.content or "").strip()
        if not reply_text and getattr(run_output, "is_paused", False):
            reply_text = (
                "I'm waiting on your confirmation. Let me know if you want to"
                " continue or cancel."
            )

        new_state: Dict[str, Any] = {}
        run_state = getattr(run_output, "session_state", None)
        if isinstance(run_state, dict) and run_state:
            new_state = run_state
        else:
            try:
                fetched_state = self.agent.get_session_state(session_id=session_id)
            except Exception:  # pragma: no cover - defensive against SDK drift
                logger.warning(
                    "agent_session_state_fetch_failed",
                    extra={"session_id": session_id},
                )
                fetched_state = None
            new_state = fetched_state or prior_state or {}

        self._ensure_datetime_reference(new_state)

        # Ensure persisted state remains JSON serializable
        await self.session_service.save_session_state(session_id, new_state)

        await self.audit_repo.create_audit_log(
            trace_id=trace_id,
            session_id=session_id,
            event_type="agent_run_completed",
            payload={
                "reply_text": reply_text,
                "is_paused": getattr(run_output, "is_paused", False),
                "tools_invoked": self._extract_tool_names(run_output),
            },
        )

        return AgentRunResult(
            reply_text=reply_text,
            session_state=new_state,
            run_output=run_output,
        )

    @staticmethod
    def _ensure_datetime_reference(state: Dict[str, Any]) -> None:
        """Guarantee the session state includes the current datetime reference."""

        if not isinstance(state, dict):
            return

        reference_data = state.setdefault("reference_data", {})
        if "current_datetime" not in reference_data:
            reference_data["current_datetime"] = build_current_datetime_payload()

    @staticmethod
    def _extract_tool_names(run_output: AgentRunOutput) -> List[str]:
        """Collect tool names from the run output messages."""

        names: List[str] = []
        for message in getattr(run_output, "messages", []) or []:
            for tool_call in getattr(message, "tool_calls", []) or []:
                name = getattr(tool_call, "name", None) or getattr(
                    tool_call, "tool_name", None
                )
                if name:
                    names.append(name)
        return names
