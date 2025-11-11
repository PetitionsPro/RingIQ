"""Dependency injection factories for FastAPI.

Provides singleton instances and factory functions for all application
dependencies including database, Redis, repositories, services, and agent.
"""

from functools import lru_cache
from redis.asyncio import Redis

from app.config import settings
from app.db import Database

# Repository imports
from app.repositories.contractor_repository import ContractorRepository
from app.repositories.booking_repository import BookingRepository
from app.repositories.hold_repository import HoldRepository
from app.repositories.idempotency_repository import IdempotencyRepository
from app.repositories.audit_repository import AuditRepository

# Service imports
from app.services.session_service import SessionService
from app.services.contractor_service import ContractorService
from app.services.hold_service import HoldService
from app.services.booking_service import BookingService
from app.services.agent_service import AgentService
from app.services.intent_service import IntentService

# Agent imports
from app.agent.agent_setup import create_booking_agent


# Singletons
_db: Database | None = None
_redis: Redis | None = None


def get_db() -> Database:
    """Get or create the singleton Database instance.
    
    Returns:
        Database instance
    """
    global _db
    if _db is None:
        _db = Database()
    return _db


def get_redis() -> Redis:
    """Get or create the singleton Redis client.
    
    Returns:
        Redis client instance
    """
    global _redis
    if _redis is None:
        _redis = Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True
        )
    return _redis


# Repository factories

def get_contractor_repo() -> ContractorRepository:
    """Create ContractorRepository instance.
    
    Returns:
        ContractorRepository with database dependency
    """
    return ContractorRepository(get_db())


def get_booking_repo() -> BookingRepository:
    """Create BookingRepository instance.
    
    Returns:
        BookingRepository with database dependency
    """
    return BookingRepository(get_db())


def get_hold_repo() -> HoldRepository:
    """Create HoldRepository instance.
    
    Returns:
        HoldRepository with database dependency
    """
    return HoldRepository(get_db())


def get_idempotency_repo() -> IdempotencyRepository:
    """Create IdempotencyRepository instance.
    
    Returns:
        IdempotencyRepository with database dependency
    """
    return IdempotencyRepository(get_db())


def get_audit_repo() -> AuditRepository:
    """Create AuditRepository instance.
    
    Returns:
        AuditRepository with database dependency
    """
    return AuditRepository(get_db())


# Service factories

@lru_cache(maxsize=1)
def get_session_service() -> SessionService:
    """Create SessionService instance.
    
    Returns:
        SessionService with Redis dependency
    """
    return SessionService(get_redis())


@lru_cache(maxsize=1)
def get_intent_service() -> IntentService:
    """Create IntentService instance."""

    return IntentService()


def get_contractor_service() -> ContractorService:
    """Create ContractorService instance.
    
    Returns:
        ContractorService with repository and Redis dependencies
    """
    return ContractorService(
        contractor_repo=get_contractor_repo(),
        audit_repo=get_audit_repo(),
        redis=get_redis()
    )


def get_hold_service() -> HoldService:
    """Create HoldService instance.
    
    Returns:
        HoldService with repository and Redis dependencies
    """
    return HoldService(
        hold_repo=get_hold_repo(),
        audit_repo=get_audit_repo(),
        redis=get_redis()
    )


@lru_cache(maxsize=1)
def get_booking_service() -> BookingService:
    """Create BookingService instance.
    
    Returns:
        BookingService with all repository and service dependencies
    """
    return BookingService(
        booking_repo=get_booking_repo(),
        hold_repo=get_hold_repo(),
        contractor_repo=get_contractor_repo(),
        idempotency_repo=get_idempotency_repo(),
        audit_repo=get_audit_repo(),
        redis=get_redis(),
        session_service=get_session_service(),
        intent_service=get_intent_service(),
        contractor_service=get_contractor_service(),
        hold_service=get_hold_service(),
    )


# Agent factory

@lru_cache(maxsize=1)
def get_agent():
    """Create or return cached BookingAgent instance.
    
    Uses lru_cache to ensure single agent instance is reused.
    
    Returns:
        Configured BookingAgent with all tools
        
    Requirements: 14.1
    """
    return create_booking_agent()


@lru_cache(maxsize=1)
def get_agent_service() -> AgentService:
    """Create or return the shared AgentService instance."""

    return AgentService(
        agent=get_agent(),
        contractor_service=get_contractor_service(),
        hold_service=get_hold_service(),
        booking_service=get_booking_service(),
        session_service=get_session_service(),
        audit_repo=get_audit_repo(),
    )
