"""Database backend selection.

SQLite is the default — zero external services needed to run the bot
locally. Set POSTGRES_DSN in .env to use PostgreSQL instead (recommended
for production/multi-shard deployments). Either way, cogs only ever see
`bot.pool` and call `.execute()` / `.fetch()` / `.fetchrow()` /
`.acquire()` on it — both backends expose that same surface, so nothing
else in the codebase needs to know which one is active.

asyncpg is only imported when POSTGRES_DSN is actually set, so it (and the
`redis` package, handled separately in utils/cache.py) stay fully optional
dependencies for local/SQLite development.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from config import Settings

log = logging.getLogger("aegis.database")

SCHEMA_PATH = Path(__file__).parent / "schema.sql"


async def create_database(settings: Settings) -> Any:
    """Returns a ready-to-use database handle — its schema has already been
    applied by the time this returns."""
    if settings.use_postgres:
        return await _create_postgres(settings.postgres_dsn)
    return await _create_sqlite(settings.sqlite_path)


async def _create_postgres(dsn: str) -> Any:
    try:
        import asyncpg
    except ImportError as exc:  # pragma: no cover - guidance for the operator
        raise SystemExit(
            "POSTGRES_DSN is set but the 'asyncpg' package isn't installed. "
            "Run `pip install asyncpg` (see requirements-postgres.txt), or "
            "unset POSTGRES_DSN to use the built-in SQLite backend instead."
        ) from exc

    pool = await asyncpg.create_pool(dsn=dsn, min_size=2, max_size=15, command_timeout=30)
    sql = SCHEMA_PATH.read_text()
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(sql)
    log.info("Connected to PostgreSQL and applied schema.")
    return pool


async def _create_sqlite(path: str) -> Any:
    from database.sqlite_backend import SQLiteDatabase

    db = SQLiteDatabase(path)
    await db.connect()
    await db.run_migrations()
    log.info(
        "Using local SQLite database at %s (set POSTGRES_DSN in .env to use PostgreSQL instead).",
        path,
    )
    return db
