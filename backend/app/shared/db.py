"""Transactions with the study context set, so RLS applies."""

from __future__ import annotations

import select
import time
from collections.abc import Iterator
from contextlib import contextmanager
from weakref import WeakKeyDictionary

import psycopg
from psycopg_pool import ConnectionPool

from backend.app.study.domain.context import RequestContext

_pools: dict[str, ConnectionPool] = {}

RECENTLY_USED_SECONDS = 30.0
_checked_out_at: WeakKeyDictionary[psycopg.Connection, float] = WeakKeyDictionary()


def _mark_as_fresh(conn: psycopg.Connection) -> None:
    """A connection the pool has just opened is alive: its first checkout needs no probe."""
    _checked_out_at[conn] = time.monotonic()


def _check_if_maybe_dead(conn: psycopg.Connection) -> None:
    """Probe a pooled connection (one round trip) only when it may be dead.

    A connection the server closed has its goodbye already waiting on the socket, which a
    zero-timeout `select` sees without a round trip. A silent loss (no goodbye) can only be
    caught by the probe, so it still runs after a while idle; the pool already closes
    connections idle for 60 s.
    """
    now = time.monotonic()
    last = _checked_out_at.get(conn)
    _checked_out_at[conn] = now
    recently_used = last is not None and now - last < RECENTLY_USED_SECONDS
    if recently_used and not select.select([conn.fileno()], [], [], 0)[0]:
        return
    ConnectionPool.check_connection(conn)


def open_pool(database_url: str, *, min_size: int = 1, max_size: int = 4) -> None:
    """Reuse connections to this database from now on (a no-op if it already has a pool).

    Opening a connection costs several round trips (TCP, TLS, authentication), which is most
    of the latency of a request when the database is far from the API. Transactions keep their
    guarantees on a reused connection because the role and the study are `SET LOCAL`.
    """
    if database_url in _pools:
        return
    pool = ConnectionPool(
        database_url,
        min_size=min_size,
        max_size=max_size,
        max_idle=60,
        max_lifetime=600,
        configure=_mark_as_fresh,
        check=_check_if_maybe_dead,
        open=False,
    )
    pool.open(wait=False)  # an unreachable database must not keep /api/health from answering
    _pools[database_url] = pool


def close_pools() -> None:
    while _pools:
        _, pool = _pools.popitem()
        pool.close()


@contextmanager
def _connection(database_url: str) -> Iterator[psycopg.Connection]:
    """A transaction: commits on a clean exit, rolls back on an exception."""
    pool = _pools.get(database_url)
    if pool is None:
        with psycopg.connect(database_url) as conn:
            yield conn
    else:
        with pool.connection() as conn:
            yield conn


@contextmanager
def study_transaction(database_url: str, context: RequestContext) -> Iterator[psycopg.Connection]:
    """Open a transaction as `rgb_app` with `app.study_id` valid only inside it.

    Commits on a clean exit and rolls back on an exception.
    """
    with _connection(database_url) as conn:
        enter_study(conn, context.study_id)
        yield conn


@contextmanager
def study_snapshot_transaction(
    database_url: str, context: RequestContext
) -> Iterator[psycopg.Connection]:
    """A read-only `REPEATABLE READ` transaction as `rgb_app` with `app.study_id` set: every
    query sees the same instant (RGB-44, the study export). It cannot write.

    The isolation level must be the first statement of the transaction, before `enter_study`.
    """
    with _connection(database_url) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        enter_study(conn, context.study_id)
        yield conn


def enter_study(conn: psycopg.Connection, study_id: str) -> None:
    """Run the current transaction as `rgb_app` with `app.study_id`, both valid only inside
    it (so they must be set again after a commit)."""
    conn.execute("SET LOCAL ROLE rgb_app")
    conn.execute("SELECT set_config('app.study_id', %s, true)", (study_id,))


@contextmanager
def identity_transaction(database_url: str) -> Iterator[psycopg.Connection]:
    """Open a transaction as `rgb_app` before the study is known (sign-in).

    Every table stays invisible until `resolve_member` finds the study; the adapter then sets
    it on this same transaction so the activation can be audited atomically.
    """
    with _connection(database_url) as conn:
        conn.execute("SET LOCAL ROLE rgb_app")
        yield conn
