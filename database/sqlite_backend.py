"""SQLite backend — used automatically whenever POSTGRES_DSN isn't set.

This gives every cog the same `execute` / `fetch` / `fetchrow` / `fetchval`
/ `acquire()` / `transaction()` surface asyncpg.Pool exposes, so none of the
query code in cogs/ needs to know or care which database is actually
running underneath. To make that possible it translates asyncpg's
`$1, $2, ...` placeholder style (which can repeat within one statement,
e.g. inside `ON CONFLICT ... DO UPDATE`) into SQLite's named parameters,
swaps a couple of Postgres-only bits of SQL (`now()`, `array_append`,
`array_remove`) for SQLite equivalents, and normalizes rows back to the
richer Python types (datetime, list) that asyncpg would have handed back.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import aiosqlite

log = logging.getLogger("aegis.database.sqlite")

SCHEMA_PATH = Path(__file__).parent / "schema_sqlite.sql"

# Columns that are TEXT[] in Postgres and get stored as JSON-encoded TEXT here.
JSON_ARRAY_COLUMNS = {"automod_banned_words"}

# Columns that are TIMESTAMPTZ in Postgres — asyncpg hands these back as
# timezone-aware datetimes, so we parse them back into the same shape
# instead of leaving them as raw ISO strings.
TIMESTAMP_COLUMNS = {"created_at", "last_daily", "last_work", "last_message_at", "closed_at"}

_PARAM_RE = re.compile(r"\$(\d+)")
_NOW_RE = re.compile(r"\bnow\(\)", re.IGNORECASE)


def _translate(query: str, args: tuple[Any, ...]) -> tuple[str, dict[str, Any]]:
    params: dict[str, Any] = {}

    def repl(match: "re.Match[str]") -> str:
        idx = int(match.group(1))
        params[f"p{idx}"] = _encode(args[idx - 1])
        return f":p{idx}"

    translated = _PARAM_RE.sub(repl, query)
    translated = _NOW_RE.sub("STRFTIME('%Y-%m-%dT%H:%M:%fZ', 'now')", translated)
    return translated, params


def _encode(value: Any) -> Any:
    if isinstance(value, (list, tuple)):
        return json.dumps(list(value))
    return value


def _parse_timestamp(value: str) -> Any:
    raw = value.rstrip("Z")
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return value


class Row(dict):
    """dict subclass so both `row["col"]` and `dict(row)` work, matching the
    parts of asyncpg.Record this codebase relies on."""


def _decode_row(raw_row: "aiosqlite.Row") -> Row:
    data = Row(dict(raw_row))
    for col in JSON_ARRAY_COLUMNS:
        if col in data and isinstance(data[col], str):
            try:
                data[col] = json.loads(data[col])
            except (TypeError, ValueError):
                data[col] = []
    for col in TIMESTAMP_COLUMNS:
        if col in data and isinstance(data[col], str):
            data[col] = _parse_timestamp(data[col])
    return data


def _array_append(raw: str | None, value: str) -> str:
    items = json.loads(raw) if raw else []
    items.append(value)
    return json.dumps(items)


def _array_remove(raw: str | None, value: str) -> str:
    items = json.loads(raw) if raw else []
    items = [i for i in items if i != value]
    return json.dumps(items)


class SQLiteTransaction:
    """`async with conn.transaction():` — mirrors asyncpg.transaction.Transaction
    closely enough for the one place this codebase uses it (economy `pay`)."""

    def __init__(self, db: "SQLiteDatabase") -> None:
        self._db = db

    async def __aenter__(self) -> "SQLiteTransaction":
        if self._db._tx_depth == 0:
            await self._db._conn.execute("BEGIN")
        self._db._tx_depth += 1
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self._db._tx_depth -= 1
        if self._db._tx_depth == 0:
            if exc_type is None:
                await self._db._conn.commit()
            else:
                await self._db._conn.rollback()


class _Acquired:
    """`pool.acquire()` — SQLite only ever has the one connection, so this
    just hands back the same database object; `conn.execute(...)` and
    `conn.transaction()` both work on it exactly like on an asyncpg
    connection acquired from a pool."""

    def __init__(self, db: "SQLiteDatabase") -> None:
        self._db = db

    async def __aenter__(self) -> "SQLiteDatabase":
        return self._db

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None


class SQLiteDatabase:
    """Drop-in stand-in for the asyncpg.Pool surface this codebase uses."""

    def __init__(self, path: str) -> None:
        self._path = path
        self._conn: aiosqlite.Connection | None = None
        self._tx_depth = 0

    async def connect(self) -> None:
        db_path = Path(self._path)
        if str(db_path) != ":memory:":
            db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self._path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL")
        await self._conn.execute("PRAGMA foreign_keys=ON")
        await self._conn.create_function("array_append", 2, _array_append)
        await self._conn.create_function("array_remove", 2, _array_remove)
        await self._conn.commit()
        log.info("SQLite database ready at %s", self._path)

    async def run_migrations(self) -> None:
        assert self._conn is not None
        sql = SCHEMA_PATH.read_text()
        await self._conn.executescript(sql)
        await self._conn.commit()
        log.info("Schema migrations applied (SQLite).")

    def acquire(self) -> _Acquired:
        return _Acquired(self)

    def transaction(self) -> SQLiteTransaction:
        return SQLiteTransaction(self)

    async def execute(self, query: str, *args: Any) -> str:
        assert self._conn is not None
        sql, params = _translate(query, args)
        cur = await self._conn.execute(sql, params)
        if self._tx_depth == 0:
            await self._conn.commit()
        verb = sql.strip().split(None, 1)[0].upper() if sql.strip() else ""
        tag = f"{verb} {cur.rowcount if cur.rowcount != -1 else 0}"
        await cur.close()
        return tag

    async def fetch(self, query: str, *args: Any) -> list[Row]:
        assert self._conn is not None
        sql, params = _translate(query, args)
        cur = await self._conn.execute(sql, params)
        rows = await cur.fetchall()
        await cur.close()
        return [_decode_row(r) for r in rows]

    async def fetchrow(self, query: str, *args: Any) -> Row | None:
        assert self._conn is not None
        sql, params = _translate(query, args)
        cur = await self._conn.execute(sql, params)
        row = await cur.fetchone()
        await cur.close()
        if sql.strip().upper().startswith(("INSERT", "UPDATE", "DELETE")) and self._tx_depth == 0:
            await self._conn.commit()
        return _decode_row(row) if row is not None else None

    async def fetchval(self, query: str, *args: Any) -> Any:
        row = await self.fetchrow(query, *args)
        if row is None:
            return None
        return next(iter(row.values()))

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
