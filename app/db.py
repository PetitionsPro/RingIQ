"""Database connection layer using asyncpg.

Provides connection pool management and transaction support.
"""

from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

import asyncpg
from asyncpg import Connection, Pool, Record

from app.config import settings


class Database:
    """Async Postgres database connection manager."""
    
    def __init__(self):
        self._pool: Pool | None = None
    
    async def init(self) -> None:
        """Initialize the connection pool."""
        if self._pool is None:
            self._pool = await asyncpg.create_pool(
                settings.DB_URL,
                min_size=1,
                max_size=10
            )
    
    async def close(self) -> None:
        """Close the connection pool."""
        if self._pool is not None:
            await self._pool.close()
            self._pool = None
    
    async def fetchrow(self, query: str, *args: Any) -> Record | None:
        """Execute a query and return a single row.
        
        Args:
            query: SQL query string
            *args: Query parameters
            
        Returns:
            Single record or None if no results
        """
        if self._pool is None:
            raise RuntimeError("Database not initialized. Call init() first.")
        
        async with self._pool.acquire() as conn:
            return await conn.fetchrow(query, *args)
    
    async def fetch(self, query: str, *args: Any) -> list[Record]:
        """Execute a query and return all rows.
        
        Args:
            query: SQL query string
            *args: Query parameters
            
        Returns:
            List of records
        """
        if self._pool is None:
            raise RuntimeError("Database not initialized. Call init() first.")
        
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, *args)
    
    async def execute(self, query: str, *args: Any) -> str:
        """Execute a query without returning results.
        
        Args:
            query: SQL query string
            *args: Query parameters
            
        Returns:
            Query execution status string
        """
        if self._pool is None:
            raise RuntimeError("Database not initialized. Call init() first.")
        
        async with self._pool.acquire() as conn:
            return await conn.execute(query, *args)
    
    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[Connection]:
        """Create a transaction context manager.
        
        Yields:
            Database connection with active transaction
            
        Example:
            async with db.transaction() as conn:
                await conn.execute("INSERT INTO ...")
                await conn.execute("UPDATE ...")
                # Commits on successful exit, rolls back on exception
        """
        if self._pool is None:
            raise RuntimeError("Database not initialized. Call init() first.")
        
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                yield conn


# Global database instance
db = Database()
