"""Session service for managing session state in Redis.

Handles loading, saving, and updating session state with slot merging.
"""

import json
from typing import Any
from redis.asyncio import Redis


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
            
        Requirements: 7.5, 13.3
        """
        # Create a copy to avoid mutating the original
        updated_state = session_state.copy()
        
        # Ensure slots key exists
        if "slots" not in updated_state:
            updated_state["slots"] = {}
        
        # Merge new slots into existing slots
        updated_state["slots"].update(slots)
        
        return updated_state
