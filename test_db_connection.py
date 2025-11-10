"""Test script to verify database connection."""

import asyncio
import os
import sys

# Set environment variables for testing
db_host = os.environ.get('DB_HOST', 'localhost')
os.environ.setdefault('DB_URL', f'postgresql://voiceai:voiceai@{db_host}:5432/voiceai')
os.environ.setdefault('REDIS_URL', 'redis://localhost:6379/0')

# Add app directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.db import db


async def test_connection():
    """Test database connection and execute a simple query."""
    try:
        # Initialize the database connection pool
        print("Initializing database connection pool...")
        await db.init()
        print("✓ Connection pool initialized")
        
        # Test fetchrow
        print("\nTesting fetchrow with simple query...")
        result = await db.fetchrow("SELECT 1 as test_value, 'hello' as test_string")
        print(f"✓ fetchrow result: {dict(result)}")
        
        # Test fetch
        print("\nTesting fetch with simple query...")
        results = await db.fetch("SELECT generate_series(1, 3) as num")
        print(f"✓ fetch result: {[dict(r) for r in results]}")
        
        # Test execute
        print("\nTesting execute with CREATE TEMP TABLE...")
        status = await db.execute("""
            CREATE TEMP TABLE test_table (
                id SERIAL PRIMARY KEY,
                name TEXT
            )
        """)
        print(f"✓ execute result: {status}")
        
        # Test transaction
        print("\nTesting transaction context manager...")
        async with db.transaction() as conn:
            await conn.execute("INSERT INTO test_table (name) VALUES ($1)", "test1")
            await conn.execute("INSERT INTO test_table (name) VALUES ($1)", "test2")
            rows = await conn.fetch("SELECT * FROM test_table")
            print(f"✓ transaction result: {[dict(r) for r in rows]}")
        
        print("\n✓ All database tests passed!")
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        # Close the connection pool
        print("\nClosing database connection pool...")
        await db.close()
        print("✓ Connection pool closed")
    
    return True


if __name__ == "__main__":
    success = asyncio.run(test_connection())
    sys.exit(0 if success else 1)
