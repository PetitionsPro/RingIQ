"""Idempotency repository for database operations.

Handles idempotency cache for preventing duplicate operations.
"""

import json
from typing import Any

from app.db import Database


class IdempotencyRepository:
    """Repository for idempotency-related database operations."""
    
    def __init__(self, db: Database):
        """Initialize repository with database connection.
        
        Args:
            db: Database instance
        """
        self.db = db
    
    async def get_cached_response(
        self,
        idem_key: str
    ) -> dict[str, Any] | None:
        """Check for cached idempotent response.
        
        Args:
            idem_key: Unique idempotency key
            
        Returns:
            Cached response as dictionary, or None if not found
        """
        query = """
            SELECT 
                id,
                idem_key,
                response,
                created_at,
                expires_at
            FROM idempotency
            WHERE idem_key = $1
        """
        
        row = await self.db.fetchrow(query, idem_key)
        
        if row is None:
            return None

        record = dict(row)
        if record.get("response") is not None:
            try:
                record["response"] = json.loads(record["response"])
            except (TypeError, json.JSONDecodeError):
                pass

        return record
    
    async def store_response(
        self,
        idem_key: str,
        response: dict[str, Any]
    ) -> None:
        """Store idempotent response.
        
        Args:
            idem_key: Unique idempotency key
            response: Response data to cache
        """
        query = """
            INSERT INTO idempotency (
                idem_key,
                response
            ) VALUES ($1, $2)
            ON CONFLICT (idem_key) DO NOTHING
        """

        response_json = json.dumps(response)
        await self.db.execute(query, idem_key, response_json)
