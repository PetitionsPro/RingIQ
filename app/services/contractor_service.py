"""Contractor service for search and quote operations.

Handles contractor search with caching, quote calculation, and audit logging.
"""

import asyncio
import json
from typing import Any
from redis.asyncio import Redis

from app.repositories.contractor_repository import ContractorRepository
from app.repositories.audit_repository import AuditRepository


class ContractorService:
    """Service for contractor-related business logic."""
    
    def __init__(
        self,
        contractor_repo: ContractorRepository,
        audit_repo: AuditRepository,
        redis: Redis
    ):
        """Initialize service with dependencies.
        
        Args:
            contractor_repo: Repository for contractor database operations
            audit_repo: Repository for audit logging
            redis: Redis client for caching
        """
        self.contractor_repo = contractor_repo
        self.audit_repo = audit_repo
        self.redis = redis
    
    async def search_contractors(
        self,
        specialization_id: str,
        area: str,
        limit: int,
        trace_id: str,
        session_id: str
    ) -> dict[str, Any]:
        """Search contractors with caching and audit logging.
        
        Checks Redis cache first, falls back to database query on cache miss.
        Caches results for 120 seconds.
        
        Args:
            specialization_id: Specialization ID to filter by
            area: Location area to filter by
            limit: Maximum number of results
            trace_id: Unique trace identifier for request
            session_id: Session identifier
            
        Returns:
            Dictionary with 'providers' list and 'cached' boolean
            
        Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 12.1, 12.2, 12.3
        """
        cache_key = f"cache:providers:{specialization_id}:{area}"
        
        # Check cache first
        cached_value = await self.redis.get(cache_key)
        if cached_value:
            try:
                providers = json.loads(cached_value)
                
                # Write audit log for cache hit
                await self.audit_repo.create_audit_log(
                    trace_id=trace_id,
                    session_id=session_id,
                    event_type="provider_search_cache_hit",
                    payload={
                        "specialization_id": specialization_id,
                        "area": area,
                        "result_count": len(providers)
                    }
                )
                
                return {
                    "providers": providers,
                    "cached": True
                }
            except json.JSONDecodeError:
                # Invalid cache data, proceed to database query
                pass
        
        # Cache miss - query database with timeout and retry
        try:
            providers = await self._query_with_retry(
                specialization_id,
                area,
                limit
            )
            
            # Cache results for 120 seconds
            await self.redis.set(
                cache_key,
                json.dumps(providers),
                ex=120
            )
            
            # Write audit log for cache miss
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="provider_search_cache_miss",
                payload={
                    "specialization_id": specialization_id,
                    "area": area,
                    "result_count": len(providers)
                }
            )
            
            return {
                "providers": providers,
                "cached": False
            }
        
        except asyncio.TimeoutError:
            # Write audit log for timeout
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="error",
                payload={
                    "error_type": "DatabaseTimeout",
                    "operation": "provider_search",
                    "specialization_id": specialization_id,
                    "area": area
                }
            )
            raise
        
        except Exception as e:
            # Write audit log for error
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="error",
                payload={
                    "error_type": type(e).__name__,
                    "message": str(e),
                    "operation": "provider_search"
                }
            )
            raise
    
    async def _query_with_retry(
        self,
        specialization_id: str,
        area: str,
        limit: int,
        max_retries: int = 3,
        timeout_secs: float = 5.0
    ) -> list[dict[str, Any]]:
        """Query database with timeout and exponential backoff retry.
        
        Args:
            specialization_id: Specialization ID to filter by
            area: Location area to filter by
            limit: Maximum number of results
            max_retries: Maximum number of retry attempts
            timeout_secs: Query timeout in seconds
            
        Returns:
            List of contractor dictionaries
            
        Raises:
            asyncio.TimeoutError: If query times out after all retries
            
        Requirements: 12.1, 12.2, 12.3
        """
        last_exception = None
        
        for attempt in range(max_retries):
            try:
                # Apply timeout to database query
                result = await asyncio.wait_for(
                    self.contractor_repo.find_by_specialization(
                        specialization_id=specialization_id,
                        area=area,
                        limit=limit
                    ),
                    timeout=timeout_secs
                )
                return result
            
            except asyncio.TimeoutError as e:
                last_exception = e
                if attempt < max_retries - 1:
                    # Exponential backoff: 100ms, 200ms, 400ms
                    await asyncio.sleep(0.1 * (2 ** attempt))
                continue
            
            except Exception:
                # Don't retry on non-timeout errors
                raise
        
        # All retries exhausted
        raise last_exception

    async def list_specializations(
        self,
        trace_id: str,
        session_id: str,
        cache_ttl_secs: int = 600
    ) -> dict[str, Any]:
        """Return all available specializations with light caching."""

        cache_key = "cache:reference:specializations"
        cached_value = await self.redis.get(cache_key)

        if cached_value:
            try:
                data = json.loads(cached_value)
                await self.audit_repo.create_audit_log(
                    trace_id=trace_id,
                    session_id=session_id,
                    event_type="specialization_list_cache_hit",
                    payload={"result_count": len(data)}
                )
                return {"specializations": data, "cached": True}
            except json.JSONDecodeError:
                pass

        records = await self.contractor_repo.list_specializations()
        await self.redis.set(cache_key, json.dumps(records), ex=cache_ttl_secs)

        await self.audit_repo.create_audit_log(
            trace_id=trace_id,
            session_id=session_id,
            event_type="specialization_list_cache_miss",
            payload={"result_count": len(records)}
        )

        return {"specializations": records, "cached": False}
    
    async def calculate_quote(
        self,
        contractor_id: str,
        specialization_id: str,
        quantity: float,
        unit: str,
        trace_id: str,
        session_id: str
    ) -> dict[str, Any]:
        """Calculate price quote and log audit.
        
        Args:
            contractor_id: Contractor UUID
            specialization_id: Specialization ID
            quantity: Quantity of units (e.g., hours)
            unit: Unit type (e.g., "hour", "day")
            trace_id: Unique trace identifier for request
            session_id: Session identifier
            
        Returns:
            Dictionary with 'amount', 'currency', and 'breakdown'
            
        Raises:
            ValueError: If quantity exceeds limit or rate not found
            
        Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 12.1, 12.2, 12.3
        """
        # Validate input
        if quantity <= 0:
            raise ValueError("Quantity must be positive")
        
        if quantity > 100:
            raise ValueError("Quantity exceeds maximum limit of 100")
        
        try:
            # Get hourly rate with timeout and retry
            hourly_rate = await self._get_rate_with_retry(
                contractor_id,
                specialization_id
            )
            
            if hourly_rate is None:
                raise ValueError(
                    f"No rate found for contractor {contractor_id} "
                    f"and specialization {specialization_id}"
                )
            
            # Calculate amount
            amount = hourly_rate * quantity
            
            # Write audit log
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="quote_calculated",
                payload={
                    "contractor_id": contractor_id,
                    "specialization_id": specialization_id,
                    "quantity": quantity,
                    "unit": unit,
                    "hourly_rate": hourly_rate,
                    "amount": amount
                }
            )
            
            return {
                "amount": amount,
                "currency": "USD",
                "breakdown": {
                    "hourly_rate": hourly_rate,
                    "quantity": quantity,
                    "unit": unit
                }
            }
        
        except asyncio.TimeoutError:
            # Write audit log for timeout
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="error",
                payload={
                    "error_type": "DatabaseTimeout",
                    "operation": "quote_calculation",
                    "contractor_id": contractor_id,
                    "specialization_id": specialization_id
                }
            )
            raise
        
        except Exception as e:
            # Write audit log for error
            await self.audit_repo.create_audit_log(
                trace_id=trace_id,
                session_id=session_id,
                event_type="error",
                payload={
                    "error_type": type(e).__name__,
                    "message": str(e),
                    "operation": "quote_calculation"
                }
            )
            raise
    
    async def _get_rate_with_retry(
        self,
        contractor_id: str,
        specialization_id: str,
        max_retries: int = 3,
        timeout_secs: float = 5.0
    ) -> float | None:
        """Get hourly rate with timeout and exponential backoff retry.
        
        Args:
            contractor_id: Contractor UUID
            specialization_id: Specialization ID
            max_retries: Maximum number of retry attempts
            timeout_secs: Query timeout in seconds
            
        Returns:
            Hourly rate as float, or None if not found
            
        Raises:
            asyncio.TimeoutError: If query times out after all retries
            
        Requirements: 12.1, 12.2, 12.3
        """
        last_exception = None
        
        for attempt in range(max_retries):
            try:
                # Apply timeout to database query
                result = await asyncio.wait_for(
                    self.contractor_repo.get_hourly_rate(
                        contractor_id=contractor_id,
                        specialization_id=specialization_id
                    ),
                    timeout=timeout_secs
                )
                return result
            
            except asyncio.TimeoutError as e:
                last_exception = e
                if attempt < max_retries - 1:
                    # Exponential backoff: 100ms, 200ms, 400ms
                    await asyncio.sleep(0.1 * (2 ** attempt))
                continue
            
            except Exception:
                # Don't retry on non-timeout errors
                raise
        
        # All retries exhausted
        raise last_exception
