"""Hybrid orchestrator that blends LLM intent detection with workflow hooks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from app.conversation.stages import ConversationStage
from app.services.intent_service import IntentResult, IntentService


@dataclass(slots=True)
class OrchestratorDecision:
    """Decision returned by the orchestrator for a single user turn."""

    intent_result: IntentResult
    action: Optional[str]
    reply_text: Optional[str]
    slots: Dict[str, Any]
    target_intent: Optional[str] = None
    knowledge_snippets: List[str] = field(default_factory=list)


class LocalDocRetriever:
    """Naive document retriever for lightweight RAG responses."""

    def __init__(self, doc_paths: Optional[Iterable[Path]] = None) -> None:
        root = Path(__file__).resolve().parents[2]
        default_paths = [root / "docs" / "AGENTOPS_QUICKREF.md"]
        self._chunks: List[str] = []

        paths = list(doc_paths) if doc_paths is not None else default_paths
        for path in paths:
            try:
                text = path.read_text(encoding="utf-8")
            except FileNotFoundError:
                continue
            self._chunks.extend(self._split_into_chunks(text))

    @staticmethod
    def _split_into_chunks(text: str) -> List[str]:
        paragraphs = [chunk.strip() for chunk in re.split(r"\n{2,}", text) if chunk.strip()]
        return paragraphs

    def find_snippets(self, query: str, limit: int = 2) -> List[str]:
        if not self._chunks:
            return []

        query_tokens = [token for token in re.split(r"\W+", query.lower()) if token]
        if not query_tokens:
            return []

        scored: List[tuple[int, str]] = []
        for chunk in self._chunks:
            lowered = chunk.lower()
            score = sum(lowered.count(token) for token in query_tokens)
            if score:
                scored.append((score, chunk))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [chunk for _, chunk in scored[:limit]]


class HybridOrchestrator:
    """Interprets transcripts and produces workflow-friendly decisions."""

    def __init__(
        self,
        intent_service: IntentService,
        *,
        retriever: Optional[LocalDocRetriever] = None,
    ) -> None:
        self._intent_service = intent_service
        self._retriever = retriever or LocalDocRetriever()

    async def decide(
        self,
        transcript: str,
        session_state: Dict[str, Any],
        *,
        stage: ConversationStage,
    ) -> OrchestratorDecision:
        """Return the next action, optional reply, and slot updates."""

        intent_result = await self._intent_service.detect_intent_and_slots(transcript, session_state)
        merged_slots = (session_state.get("slots", {}) or {}).copy()
        merged_slots.update(intent_result.slots)
        projected_state = dict(session_state)
        projected_state["slots"] = merged_slots

        action: Optional[str] = None
        reply_text: Optional[str] = None
        target_intent: Optional[str] = None
        knowledge_snippets: List[str] = []

        intent = intent_result.intent

        # Context-aware interpretation for short affirmatives like "yes", "sure", "ok"
        lowered = transcript.strip().lower()
        meta = session_state.get("_stage_meta") or {}
        last_prompt = str(meta.get("last_prompt") or "").lower()
        last_suggested_action = str(meta.get("last_suggested_action") or "").lower()
        # sub_stage can be inspected from state if we need finer-grained control
        # sub_stage_raw = session_state.get("flow_sub_stage")
        # Simple affirmative/negative lexicons
        affirmatives = {"yes", "yeah", "yup", "sure", "ok", "okay", "please do", "do it", "go ahead", "sounds good", "proceed", "confirm"}
        negatives = {"no", "nope", "not now", "cancel", "stop"}

        if lowered in affirmatives and intent in {"unknown", "search"}:
            # Deterministic mapping using last_suggested_action first
            if last_suggested_action == "hold":
                intent = "hold"
            elif last_suggested_action == "confirm":
                intent = "confirmation"
            else:
                # Fallback to heuristics based on last prompt and stage
                if "hold" in last_prompt or stage == ConversationStage.QUOTE:
                    intent = "hold"
                elif "confirm" in last_prompt or stage == ConversationStage.BOOKING:
                    intent = "confirmation"
        elif lowered in negatives and intent in {"unknown", "search", "quote"}:
            # User negated; if we were prompting for confirmation/hold, reset to discovery
            action = "reset"
            return OrchestratorDecision(
                intent_result=intent_result,
                action=action,
                reply_text=None,
                slots=merged_slots,
                target_intent=None,
                knowledge_snippets=[],
            )
        if intent == "greeting":
            # Handle greetings with a welcoming response
            action = "greeting"
            reply_text = None  # Will be handled by booking service
        elif intent == "cancellation":
            action = "reset"
        elif intent == "status":
            action = "status"
        elif intent in {"search", "quote"}:
            missing = self._intent_service.missing_slots_for_intent("search", projected_state)
            if missing:
                action = "collect_slots"
                target_intent = "search"
            else:
                action = "quote"
                target_intent = "search"
        elif intent == "hold":
            # Hold stage removed: treat 'hold' as a request to proceed to booking confirmation
            missing = self._intent_service.missing_slots_for_intent("confirmation", projected_state)
            if missing:
                action = "collect_slots"
                target_intent = "confirmation"
            else:
                action = "confirm"
                target_intent = "confirmation"
        elif intent == "confirmation":
            missing = self._intent_service.missing_slots_for_intent("confirmation", projected_state)
            if missing:
                action = "collect_slots"
                target_intent = "confirmation"
            else:
                action = "confirm"
                target_intent = "confirmation"
        elif intent == "quote":
            action = "quote"
            target_intent = "search"
        else:
            # Fallback: if we've already collected enough slots for search, proceed
            missing = self._intent_service.missing_slots_for_intent("search", projected_state)
            if not missing:
                action = "quote"
                target_intent = "search"
            else:
                knowledge_snippets = self._retriever.find_snippets(transcript)
                if knowledge_snippets:
                    reply_text = knowledge_snippets[0]
                else:
                    reply_text = (
                        "I'm here to help you schedule contractors. "
                        "Tell me the service you need and the area so I can search."
                    )

        if action == "quote" and stage == ConversationStage.BOOKING:
            action = "confirm"
            target_intent = "confirmation"

        return OrchestratorDecision(
            intent_result=intent_result,
            action=action,
            reply_text=reply_text,
            slots=merged_slots,
            target_intent=target_intent,
            knowledge_snippets=knowledge_snippets,
        )
