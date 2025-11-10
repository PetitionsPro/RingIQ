"""Hold repository for database operations.

Handles hold creation, queries, and status updates.
"""

import json
from typing import Any

from app.db import Database


class HoldRepository:
    """Repository for hold-related database operations."""
    
    def __init__(self, db: Database):
        """Initialize repository with database connection.
        
        Args:
            db: Database instance
        """
        self.db = db
    
    async def create_hold(
        self,
        hold_data: dict[str, Any]
    ) -> dict[str, Any]:
        """Insert hold record.
        
        Args:
            hold_data: Dictionary with hold fields:
                - contractor_id, user_id, booking_payload, hold_token,
                  status, expires_at
                  
        Returns:
            Created hold record as dictionary
        """
        query = """
            INSERT INTO holds (
                contractor_id,
                user_id,
                booking_payload,
                hold_token,
                status,
                expires_at
            ) VALUES ($1, $2, $3, $4, $5, $6)
            RETURNING 
                id,
                contractor_id,
                user_id,
                booking_payload,
                hold_token,
                status,
                expires_at,
                created_at
        """
        
        payload_json = json.dumps(hold_data.get("booking_payload", {}))

        row = await self.db.fetchrow(
            query,
            hold_data["contractor_id"],
            hold_data["user_id"],
            payload_json,
            hold_data["hold_token"],
            hold_data.get("status", "HELD"),
            hold_data["expires_at"]
        )
        
        record = dict(row)
        if record.get("booking_payload") is not None:
            try:
                record["booking_payload"] = json.loads(record["booking_payload"])
            except (TypeError, json.JSONDecodeError):
                pass

        return record
    
    async def find_by_token(
        self,
        hold_token: str
    ) -> dict[str, Any] | None:
        """Query hold by token.
        
        Args:
            hold_token: Unique hold token string
            
        Returns:
            Hold record as dictionary, or None if not found
        """
        query = """
            SELECT 
                id,
                contractor_id,
                user_id,
                booking_payload,
                hold_token,
                status,
                expires_at,
                created_at
            FROM holds
            WHERE hold_token = $1
        """
        
        row = await self.db.fetchrow(query, hold_token)
        
        if row is None:
            return None

        record = dict(row)
        if record.get("booking_payload") is not None:
            try:
                record["booking_payload"] = json.loads(record["booking_payload"])
            except (TypeError, json.JSONDecodeError):
                pass

        return record
    
    async def update_status(
        self,
        hold_token: str,
        status: str
    ) -> bool:
        """Update hold status.
        
        Args:
            hold_token: Unique hold token string
            status: New status value (e.g., 'CANCELLED', 'CONFIRMED')
            
        Returns:
            True if update succeeded, False if hold not found
        """
        query = """
            UPDATE holds
            SET status = $2
            WHERE hold_token = $1
        """
        
        result = await self.db.execute(query, hold_token, status)
        
        # Result format is "UPDATE n" where n is number of rows affected
        return result == "UPDATE 1"
