"""Tests for Redis helpers - lock and hold operations.

Verifies lock acquire/release and hold set/release with running Redis service.
"""

import asyncio
import json
from typing import AsyncIterator

import pytest
import pytest_asyncio
from redis.asyncio import Redis

from app.redis_helpers import acquire_lock, release_hold, release_lock, set_hold
from app.config import settings


@pytest_asyncio.fixture
async def redis_client() -> AsyncIterator[Redis]:
    """Create Redis client for testing."""
    client = Redis.from_url(settings.REDIS_URL, decode_responses=True)
    yield client
    await client.aclose()


@pytest.mark.asyncio
async def test_acquire_lock_success(redis_client: Redis) -> None:
    """Test successful lock acquisition."""
    lock_key = "test:lock:session1"
    owner = "owner-token-123"
    ttl_ms = 5000

    # Clean up any existing key
    await redis_client.delete(lock_key)

    # Acquire lock
    result = await acquire_lock(redis_client, lock_key, owner, ttl_ms)
    assert result is True

    # Verify key exists
    value = await redis_client.get(lock_key)
    assert value == owner

    # Clean up
    await redis_client.delete(lock_key)


@pytest.mark.asyncio
async def test_acquire_lock_already_held(redis_client: Redis) -> None:
    """Test lock acquisition fails when already held."""
    lock_key = "test:lock:session2"
    owner1 = "owner-1"
    owner2 = "owner-2"
    ttl_ms = 5000

    # Clean up
    await redis_client.delete(lock_key)

    # First acquisition succeeds
    result1 = await acquire_lock(redis_client, lock_key, owner1, ttl_ms)
    assert result1 is True

    # Second acquisition fails
    result2 = await acquire_lock(redis_client, lock_key, owner2, ttl_ms)
    assert result2 is False

    # Clean up
    await redis_client.delete(lock_key)


@pytest.mark.asyncio
async def test_release_lock_success(redis_client: Redis) -> None:
    """Test successful lock release with correct owner token."""
    lock_key = "test:lock:session3"
    owner = "owner-token-456"
    ttl_ms = 5000

    # Clean up
    await redis_client.delete(lock_key)

    # Acquire lock
    await acquire_lock(redis_client, lock_key, owner, ttl_ms)

    # Release lock with correct owner
    result = await release_lock(redis_client, lock_key, owner)
    assert result is True

    # Verify key is deleted
    value = await redis_client.get(lock_key)
    assert value is None


@pytest.mark.asyncio
async def test_release_lock_wrong_owner(redis_client: Redis) -> None:
    """Test lock release fails with wrong owner token."""
    lock_key = "test:lock:session4"
    owner = "owner-correct"
    wrong_owner = "owner-wrong"
    ttl_ms = 5000

    # Clean up
    await redis_client.delete(lock_key)

    # Acquire lock
    await acquire_lock(redis_client, lock_key, owner, ttl_ms)

    # Try to release with wrong owner
    result = await release_lock(redis_client, lock_key, wrong_owner)
    assert result is False

    # Verify key still exists
    value = await redis_client.get(lock_key)
    assert value == owner

    # Clean up
    await redis_client.delete(lock_key)


@pytest.mark.asyncio
async def test_set_hold_success(redis_client: Redis) -> None:
    """Test successful hold creation."""
    hold_key = "test:hold:contractor:123"
    hold_data = {
        "user_id": "user-789",
        "hold_token": "hold-token-abc",
        "contractor_id": "123",
    }
    ttl_secs = 120

    # Clean up
    await redis_client.delete(hold_key)

    # Set hold
    result = await set_hold(redis_client, hold_key, hold_data, ttl_secs)
    assert result is True

    # Verify key exists and data is correct
    value = await redis_client.get(hold_key)
    assert value is not None

    stored_data = json.loads(value)
    assert stored_data == hold_data

    # Clean up
    await redis_client.delete(hold_key)


@pytest.mark.asyncio
async def test_set_hold_already_exists(redis_client: Redis) -> None:
    """Test hold creation fails when key already exists."""
    hold_key = "test:hold:contractor:456"
    hold_data1 = {"user_id": "user-1", "hold_token": "token-1"}
    hold_data2 = {"user_id": "user-2", "hold_token": "token-2"}
    ttl_secs = 120

    # Clean up
    await redis_client.delete(hold_key)

    # First hold succeeds
    result1 = await set_hold(redis_client, hold_key, hold_data1, ttl_secs)
    assert result1 is True

    # Second hold fails
    result2 = await set_hold(redis_client, hold_key, hold_data2, ttl_secs)
    assert result2 is False

    # Clean up
    await redis_client.delete(hold_key)


@pytest.mark.asyncio
async def test_release_hold_success(redis_client: Redis) -> None:
    """Test successful hold release with correct token."""
    hold_key = "test:hold:contractor:789"
    hold_token = "hold-token-xyz"
    hold_data = {
        "user_id": "user-999",
        "hold_token": hold_token,
        "contractor_id": "789",
    }
    ttl_secs = 120

    # Clean up
    await redis_client.delete(hold_key)

    # Set hold
    await set_hold(redis_client, hold_key, hold_data, ttl_secs)

    # Release hold with correct token
    result = await release_hold(redis_client, hold_key, hold_token)
    assert result is True

    # Verify key is deleted
    value = await redis_client.get(hold_key)
    assert value is None


@pytest.mark.asyncio
async def test_release_hold_wrong_token(redis_client: Redis) -> None:
    """Test hold release fails with wrong token."""
    hold_key = "test:hold:contractor:999"
    correct_token = "hold-token-correct"
    wrong_token = "hold-token-wrong"
    hold_data = {
        "user_id": "user-888",
        "hold_token": correct_token,
        "contractor_id": "999",
    }
    ttl_secs = 120

    # Clean up
    await redis_client.delete(hold_key)

    # Set hold
    await set_hold(redis_client, hold_key, hold_data, ttl_secs)

    # Try to release with wrong token
    result = await release_hold(redis_client, hold_key, wrong_token)
    assert result is False

    # Verify key still exists
    value = await redis_client.get(hold_key)
    assert value is not None

    # Clean up
    await redis_client.delete(hold_key)


@pytest.mark.asyncio
async def test_lock_ttl_expiration(redis_client: Redis) -> None:
    """Test that lock expires after TTL."""
    lock_key = "test:lock:ttl"
    owner = "owner-ttl"
    ttl_ms = 100  # 100ms for quick test

    # Clean up
    await redis_client.delete(lock_key)

    # Acquire lock
    await acquire_lock(redis_client, lock_key, owner, ttl_ms)

    # Wait for expiration
    await asyncio.sleep(0.2)

    # Verify key is gone
    value = await redis_client.get(lock_key)
    assert value is None
