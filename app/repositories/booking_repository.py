"""Booking repository for database operations.

Handles booking creation and queries.
"""

from typing import Any

from app.db import Database


class BookingRepository:
    """Repository for booking-related database operations."""
    
    def __init__(self, db: Database):
        """Initialize repository with database connection.
        
        Args:
            db: Database instance
        """
        self.db = db
    
    async def create_booking(
        self,
        booking_data: dict[str, Any]
    ) -> dict[str, Any]:
        """Insert booking record.
        
        Args:
            booking_data: Dictionary with booking fields:
                - booking_ref, contractor_id, user_id, specialization_id,
                  payload, amount, currency, status, start_ts, end_ts
                  
        Returns:
            Created booking record as dictionary
            
        Raises:
            asyncpg.exceptions.ExclusionViolationError: If overlapping booking exists
        """
        query = """
            INSERT INTO bookings (
                booking_ref,
                contractor_id,
                user_id,
                specialization_id,
                payload,
                amount,
                currency,
                status,
                start_ts,
                end_ts
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
            RETURNING 
                id,
                booking_ref,
                contractor_id,
                user_id,
                specialization_id,
                payload,
                amount,
                currency,
                status,
                start_ts,
                end_ts,
                created_at,
                updated_at
        """
        
        row = await self.db.fetchrow(
            query,
            booking_data["booking_ref"],
            booking_data["contractor_id"],
            booking_data["user_id"],
            booking_data["specialization_id"],
            booking_data["payload"],
            booking_data["amount"],
            booking_data.get("currency", "USD"),
            booking_data.get("status", "PENDING"),
            booking_data["start_ts"],
            booking_data["end_ts"]
        )
        
        return dict(row)
    
    async def find_by_ref(
        self,
        booking_ref: str
    ) -> dict[str, Any] | None:
        """Query booking by reference.
        
        Args:
            booking_ref: Unique booking reference string
            
        Returns:
            Booking record as dictionary, or None if not found
        """
        query = """
            SELECT 
                id,
                booking_ref,
                contractor_id,
                user_id,
                specialization_id,
                payload,
                amount,
                currency,
                status,
                start_ts,
                end_ts,
                created_at,
                updated_at
            FROM bookings
            WHERE booking_ref = $1
        """
        
        row = await self.db.fetchrow(query, booking_ref)
        
        if row is None:
            return None
        
        return dict(row)
    
    async def find_by_user(
        self,
        user_id: str
    ) -> list[dict[str, Any]]:
        """Query all bookings for a user.
        
        Args:
            user_id: User UUID
            
        Returns:
            List of booking records as dictionaries
        """
        query = """
            SELECT 
                id,
                booking_ref,
                contractor_id,
                user_id,
                specialization_id,
                payload,
                amount,
                currency,
                status,
                start_ts,
                end_ts,
                created_at,
                updated_at
            FROM bookings
            WHERE user_id = $1
            ORDER BY created_at DESC
        """
        
        rows = await self.db.fetch(query, user_id)
        
        return [dict(row) for row in rows]
