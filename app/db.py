"""Подключение к PostgreSQL по DATABASE_URL.

На проверке платформа сама поднимает базу и передаёт её адрес; локально его задаёт compose.yaml.
"""

import os

import psycopg
from psycopg.types.json import Jsonb

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://app:app@localhost:5432/app")

SCHEMA = """
CREATE TABLE IF NOT EXISTS imports (
    id         SERIAL PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS records (
    dataset TEXT  NOT NULL,
    key     TEXT  NOT NULL,
    data    JSONB NOT NULL,
    PRIMARY KEY (dataset, key)
);
"""


def connect() -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL, connect_timeout=5)


def migrate() -> None:
    with connect() as conn:
        conn.execute(SCHEMA)


def ping() -> bool:
    try:
        with connect() as conn:
            conn.execute("SELECT 1")
        return True
    except psycopg.Error:
        return False


def load(dataset: str) -> dict[str, dict]:
    with connect() as conn:
        return dict(conn.execute("SELECT key, data FROM records WHERE dataset = %s", (dataset,)))


def save(dataset: str, rows: dict[str, dict]) -> None:
    with connect() as conn:
        conn.cursor().executemany(
            "INSERT INTO records (dataset, key, data) VALUES (%s, %s, %s)",
            [(dataset, key, Jsonb(row)) for key, row in rows.items()],
        )


def counts() -> dict[str, int]:
    with connect() as conn:
        return dict(conn.execute("SELECT dataset, count(*) FROM records GROUP BY dataset"))
    