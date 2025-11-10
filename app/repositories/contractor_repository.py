"""Contractor repository for database operations.

Handles contractor search and rate queries.
"""

from typing import Any

from app.db import Database


class ContractorRepository:
    """Repository for contractor-related database operations."""
    
    def __init__(self, db: Database):
        """Initialize repository with database connection.
        
        Args:
            db: Database instance
        """
        self.db = db
    
    async def find_by_specialization(
        self,
        specialization_id: str,
        area: str,
        limit: int = 5
    ) -> list[dict[str, Any]]:
        """Query contractors by specialization and location.
        
        Args:
            specialization_id: Specialization ID to filter by
            area: Location area to filter by (case-insensitive)
            limit: Maximum number of results to return
            
        Returns:
            List of contractor dictionaries with fields:
            - contractor_id, name, company_name, hourly_rate, rating, address
        """
        query = """
            SELECT 
                c.id as contractor_id,
                c.name,
                c.company_name,
                cs.hourly_rate,
                c.rating,
                c.address
            FROM contractor c
            INNER JOIN contractor_specialization cs 
                ON c.id = cs.contractor_id
            WHERE cs.specialization_id = $1
                AND c.location ILIKE $2
            ORDER BY c.rating DESC
            LIMIT $3
        """
        
        # Add wildcards for ILIKE pattern matching
        area_pattern = f"%{area}%"
        
        rows = await self.db.fetch(query, specialization_id, area_pattern, limit)
        
        return [dict(row) for row in rows]
    
    async def get_hourly_rate(
        self,
        contractor_id: str,
        specialization_id: str
    ) -> float | None:
        """Get hourly rate for contractor-specialization pair.
        
        Args:
            contractor_id: Contractor UUID
            specialization_id: Specialization ID
            
        Returns:
            Hourly rate as float, or None if not found
        """
        query = """
            SELECT hourly_rate
            FROM contractor_specialization
            WHERE contractor_id = $1
                AND specialization_id = $2
        """
        
        row = await self.db.fetchrow(query, contractor_id, specialization_id)
        
        if row is None:
            return None
        
        return float(row["hourly_rate"])
