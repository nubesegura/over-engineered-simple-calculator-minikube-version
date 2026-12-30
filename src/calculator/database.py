"""PostgreSQL storage of the calculations, used only when PGHOST is set.

libpq reads PGHOST, PGPORT, PGUSER, PGPASSWORD and PGDATABASE from the environment.
"""

from collections.abc import Mapping
from decimal import Decimal
from threading import BoundedSemaphore
from uuid import UUID

import psycopg

# A retry after a lost connection may repeat an insert that did commit.
_INSERT = (
    "INSERT INTO calculations (id, operation, operand_a, operand_b, result) "
    "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING"
)
POOL_SIZE = 4
WAIT_SECONDS = 3


class Database:
    """A small pool of connections, opened on demand.

    The service starts without the database and recovers alone when it comes back.
    """

    def __init__(self) -> None:
        self._slots = BoundedSemaphore(POOL_SIZE)
        self._idle: list[psycopg.Connection] = []

    def save(
        self, calculation_id: UUID, operation: str, a: Decimal, b: Decimal, result: Decimal
    ) -> None:
        row = (calculation_id, operation, a, b, result)
        if not self._slots.acquire(timeout=WAIT_SECONDS):
            raise TimeoutError("No database connection is free.")
        try:
            try:
                connection = self._idle.pop()
            except IndexError:
                self._insert(_connect(), row)
                return
            try:
                self._insert(connection, row)
            except psycopg.OperationalError:
                # The idle connection was broken, for example by a database restart.
                self._insert(_connect(), row)
        finally:
            self._slots.release()

    def _insert(self, connection: psycopg.Connection, row: tuple[object, ...]) -> None:
        try:
            connection.execute(_INSERT, row)
        except BaseException:
            connection.close()
            raise
        self._idle.append(connection)

    def close(self) -> None:
        while self._idle:
            self._idle.pop().close()


def _connect() -> psycopg.Connection:
    # Short timeouts: a database that is down must turn into a quick 500, never a hung request.
    return psycopg.connect(
        autocommit=True,
        connect_timeout=2,
        tcp_user_timeout=3000,
        options="-c statement_timeout=3000",
    )


def database_from_env(env: Mapping[str, str]) -> Database | None:
    if not env.get("PGHOST"):
        return None
    missing = [name for name in ("PGUSER", "PGPASSWORD", "PGDATABASE") if not env.get(name)]
    if missing:
        raise ValueError(f"PGHOST is set, so these are required too: {', '.join(missing)}")
    if not env.get("PGPORT", "5432").isdigit():
        raise ValueError("PGPORT must be a number.")
    return Database()
