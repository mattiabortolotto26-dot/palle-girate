"""Accesso a PostgreSQL con pool di connessioni e transazioni esplicite."""
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings

_pool: ConnectionPool | None = None
SCHEMA_FILE = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def init_pool(url: str | None = None, max_size: int | None = None) -> ConnectionPool:
    global _pool
    if _pool is not None:
        _pool.close()
    _pool = ConnectionPool(
        url or settings.database_url,
        min_size=1,
        max_size=max_size or settings.db_pool_max,
        kwargs={"row_factory": dict_row, "autocommit": False},
        open=True,
    )
    return _pool


def pool() -> ConnectionPool:
    if _pool is None:
        init_pool()
    return _pool


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def tx():
    """Transazione ACID (READ COMMITTED + lock espliciti). Commit a fine blocco, rollback su eccezione."""
    with pool().connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                yield cur


def reset_schema(url: str | None = None) -> None:
    """Ricrea da zero lo schema (usato da `python -m app.cli init-db` e dai test)."""
    with psycopg.connect(url or settings.database_url, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS public CASCADE")
        conn.execute("CREATE SCHEMA public")
        conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
