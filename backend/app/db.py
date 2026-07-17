"""Postgres access. Plain SQL via psycopg — no ORM.

Each caller gets a fresh connection via get_conn() and is responsible for
closing it (use `with get_conn() as conn:` — psycopg commits on clean exit,
rolls back on exception).
"""

import psycopg

from app.config import get_settings


def get_conn() -> psycopg.Connection:
    return psycopg.connect(get_settings().database_url)
