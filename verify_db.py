#!/usr/bin/env python3
"""Quick verification script for database connection layer."""

import asyncio
import sys
import os

# Set environment variables for testing
# Use postgres hostname when running in Docker network
db_host = os.environ.get('DB_HOST', 'localhost')
os.environ.setdefault('DB_URL', f'postgresql://voiceai:voiceai@{db_host}:5432/voiceai')
os.environ.setdefault('REDIS_URL', 'redis://localhost:6379/0')

try:
    from app.db import db
    from app.config import settings
    
    async def verify():
        print(f"Testing connection to: {settings.DB_URL}")
        await db.init()
        result = await db.fetchrow("SELECT 1 as test")
        print(f"✓ Connection successful: {dict(result)}")
        await db.close()
        return True
    
    asyncio.run(verify())
    print("\n✓ Database layer verification passed!")
except Exception as e:
    print(f"\n✗ Verification failed: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
