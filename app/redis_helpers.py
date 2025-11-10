"""Redis helpers for distributed locking and hold management.

Provides primitives for:
- Distributed session locking with owner token verification
- Temporary contractor holds with TTL
"""

import json
from typing import Any
from redis.asyncio import Redis


# Lua script for safe lock release with owner token verification
# Only deletes the key if the stored value matches the owner token
RELEASE_LOCK_SCRIPT = """
if redis.call("GET", KEYS[1]) == ARGV[1] then
    return redis.call("DEL", KEYS[1])
end
return 0
"""


async def acquire_lock(
    redis: Redis,
    lock_key: str,
    owner: str,
    ttl_ms: int
) -> bool:
    """Acquire a distributed lock using Redis SET NX PX.
    
    Args:
        redis: Redis client instance
        lock_key: Key for the lock (e.g., "lock:session:abc123")
        owner: Unique owner token to identify lock holder
        ttl_ms: Time-to-live in milliseconds
        
    Returns:
        True if lock was acquired, False if already held by another owner
        
    Requirements: 7.1, 7.2, 7.4
    """
    result = await redis.set(
        lock_key,
        owner,
        nx=True,  # Only set if key doesn't exist
        px=ttl_ms  # Set TTL in milliseconds
    )
    return result is not None


async def release_lock(
    redis: Redis,
    lock_key: str,
    owner: str
) -> bool:
    """Release a distributed lock using Lua script for atomic check-and-delete.
    
    Only releases the lock if the owner token matches, preventing accidental
    release of locks acquired by other processes.
    
    Args:
        redis: Redis client instance
        lock_key: Key for the lock
        owner: Owner token that must match the stored value
        
    Returns:
        True if lock was released, False if owner didn't match or key not found
        
    Requirements: 7.2, 7.4
    """
    result = await redis.eval(
        RELEASE_LOCK_SCRIPT,
        1,  # Number of keys
        lock_key,  # KEYS[1]
        owner  # ARGV[1]
    )
    return result == 1


async def set_hold(
    redis: Redis,
    hold_key: str,
    value_json: dict[str, Any],
    ttl_secs: int
) -> bool:
    """Create a temporary hold using Redis SETNX with TTL.
    
    Args:
        redis: Redis client instance
        hold_key: Key for the hold (e.g., "hold:contractor:xyz789")
        value_json: Dictionary containing hold data (user_id, hold_token, etc.)
        ttl_secs: Time-to-live in seconds
        
    Returns:
        True if hold was created, False if key already exists
        
    Requirements: 3.1, 3.2
    """
    # Serialize dict to JSON string
    value_str = json.dumps(value_json)
    
    result = await redis.set(
        hold_key,
        value_str,
        nx=True,  # Only set if key doesn't exist
        ex=ttl_secs  # Set TTL in seconds
    )
    return result is not None


async def release_hold(
    redis: Redis,
    hold_key: str,
    owner_token: str
) -> bool:
    """Release a hold with owner token verification.
    
    Only releases the hold if the stored hold_token matches the provided
    owner_token, preventing unauthorized hold cancellation.
    
    Args:
        redis: Redis client instance
        hold_key: Key for the hold
        owner_token: Token that must match the hold_token in stored data
        
    Returns:
        True if hold was released, False if token didn't match or key not found
        
    Requirements: 3.2
    """
    # Get current value
    value_str = await redis.get(hold_key)
    if value_str is None:
        return False
    
    # Deserialize and verify owner token
    try:
        value_json = json.loads(value_str)
        stored_token = value_json.get("hold_token")
        
        if stored_token == owner_token:
            # Delete the key
            deleted = await redis.delete(hold_key)
            return deleted > 0
        else:
            return False
    except (json.JSONDecodeError, KeyError):
        return False
