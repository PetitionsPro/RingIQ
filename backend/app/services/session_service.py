"""Session service for managing session state in Redis.

Handles loading, saving, and updating session state with slot merging.
"""

import json
from typing import Any, Optional, TYPE_CHECKING
from redis.asyncio import Redis  # type: ignore[attr-defined]

if TYPE_CHECKING:  # pragma: no cover - typing helper
    from app.conversation.stages import (
        ConversationStage,
        ConversationSubStage,
        StageTracking,
    )


class SessionService:
    """Service for session state management."""
    
    def __init__(self, redis: Redis):
        """Initialize service with Redis client.
        
        Args:
            redis: Redis client instance
        """
        self.redis = redis
    
    async def load_session_state(
        self,
        session_id: str
    ) -> dict[str, Any]:
        """Load session state from Redis.
        
        Args:
            session_id: Unique session identifier
            
        Returns:
            Session state dictionary, or empty dict if not found
            
        Requirements: 7.5, 13.3
        """
        key = f"session:{session_id}:state"
        value_str = await self.redis.get(key)
        
        if value_str is None:
            return {}
        
        try:
            return json.loads(value_str)
        except json.JSONDecodeError:
            return {}
    
    async def save_session_state(
        self,
        session_id: str,
        state: dict[str, Any],
        ttl_secs: int = 3600
    ) -> None:
        """Persist session state to Redis with TTL.
        
        Args:
            session_id: Unique session identifier
            state: Session state dictionary to persist
            ttl_secs: Time-to-live in seconds (default: 1 hour)
            
        Requirements: 7.5, 13.3
        """
        key = f"session:{session_id}:state"
        value_str = json.dumps(state)
        
        await self.redis.set(key, value_str, ex=ttl_secs)
    
    def apply_slot_updates(
        self,
        session_state: dict[str, Any],
        slots: dict[str, Any]
    ) -> dict[str, Any]:
        """Merge detected slots into session state.
        
        Updates the session state with new slot values. If a slot value
        changes significantly (e.g., different contractor), dependent state
        like holds should be invalidated by the caller.
        
        Args:
            session_state: Current session state dictionary
            slots: New slots to merge into state
            
        Returns:
            Updated session state dictionary
            
        """
        # Create a copy to avoid mutating the original
        updated_state = session_state.copy()
        
        # Ensure slots key exists
        if "slots" not in updated_state:
            updated_state["slots"] = {}
        
        # Merge new slots into existing slots
        updated_state["slots"].update(slots)
        
        return updated_state

    def update_stage(
        self,
        session_state: dict[str, Any],
        stage: "ConversationStage",
        *,
        sub_stage: Optional["ConversationSubStage"] = None,
    ) -> "StageTracking":
        """Persist a new stage and reset its tracking metadata."""

        from app.conversation import stages as stage_utils

        return stage_utils.set_stage(session_state, stage, sub_stage=sub_stage)

    def mark_stage_retry(
        self,
        session_state: dict[str, Any],
        stage: "ConversationStage",
        *,
        intent: Optional[str] = None,
    ) -> "StageTracking":
        """Increment retry counters when remaining inside the same stage."""

        from app.conversation import stages as stage_utils

        return stage_utils.mark_stage_retry(session_state, stage, intent=intent)

    def record_prompt(self, session_state: dict[str, Any], prompt: str) -> None:
        """Remember the last prompt delivered to the user for diagnostics."""

        from app.conversation import stages as stage_utils

        stage_utils.set_last_prompt(session_state, prompt)
        
        # Also maintain conversation history (last 3 exchanges)
        history = session_state.setdefault("_conversation_history", [])
        history.append({"role": "assistant", "content": prompt})
        # Keep only last 6 messages (3 exchanges = 3 user + 3 assistant)
        if len(history) > 6:
            session_state["_conversation_history"] = history[-6:]

    def record_user_message(self, session_state: dict[str, Any], message: str) -> None:
        """Record user message in conversation history."""
        history = session_state.setdefault("_conversation_history", [])
        history.append({"role": "user", "content": message})
        # Keep only last 6 messages (3 exchanges)
        if len(history) > 6:
            session_state["_conversation_history"] = history[-6:]
    
    def get_conversation_history(self, session_state: dict[str, Any], limit: int = 6) -> list[dict[str, str]]:
        """Get recent conversation history."""
        history = session_state.get("_conversation_history", [])
        return history[-limit:] if history else []

    def last_prompt(self, session_state: dict[str, Any]) -> Optional[str]:
        """Return the last prompt sent to the user if recorded."""

        from app.conversation import stages as stage_utils

        return stage_utils.get_last_prompt(session_state)
