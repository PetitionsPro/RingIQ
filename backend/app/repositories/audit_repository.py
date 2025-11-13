"""Audit repository for database operations.

Handles audit log creation for system events.
"""

import json
from typing import Any

from app.db import Database


class AuditRepository:
    """Repository for audit-related database operations."""
    
    def __init__(self, db: Database):
        """Initialize repository with database connection.
        
        Args:
            db: Database instance
        """
        self.db = db
    
    async def create_audit_log(
        self,
        trace_id: str,
        session_id: str,
        event_type: str,
        payload: dict[str, Any]
    ) -> None:
        """Write audit log entry.
        
        Args:
            trace_id: Unique trace identifier for request
            session_id: Session identifier
            event_type: Type of event being logged
            payload: Event data as dictionary
        """
        query = """
            INSERT INTO audits (
                trace_id,
                session_id,
                event_type,
                payload
            ) VALUES ($1, $2, $3, $4)
        """
        
        # Serialize payload to JSON string for JSONB column
        payload_json = json.dumps(payload)
        
        await self.db.execute(query, trace_id, session_id, event_type, payload_json)
