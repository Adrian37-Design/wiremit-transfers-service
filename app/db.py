from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Iterator, Protocol


class DatabaseError(RuntimeError):
    """Raised when the database cannot be reached or fails unexpectedly."""


class TransferRepository(Protocol):
    def ping(self) -> None: ...

    def customer_exists(self, customer_id: int) -> bool: ...

    def recipient_belongs_to_customer(self, recipient_id: int, customer_id: int) -> bool: ...

    def create_transfer(
        self,
        customer_id: int,
        recipient_id: int,
        amount: Decimal,
        fee: Decimal,
        total: Decimal,
    ) -> dict[str, Any]: ...

    def get_transfer(self, transfer_id: int) -> dict[str, Any] | None: ...

    def cancel_transfer(self, transfer_id: int) -> tuple[str, dict[str, Any] | None]: ...

    def list_customer_transfers(
        self, customer_id: int, status: str | None = None
    ) -> list[dict[str, Any]]: ...

    def list_customers_with_recipients(self) -> list[dict[str, Any]]: ...

    def close(self) -> None: ...


class PostgresTransferRepository:
    def __init__(self, database_url: str, max_size: int = 10, timeout: float = 3.0) -> None:
        import psycopg
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool, PoolTimeout

        self._db_errors = (psycopg.Error, PoolTimeout, OSError)
        self._timeout = timeout
        self._pool = ConnectionPool(
            conninfo=database_url,
            min_size=0,
            max_size=max_size,
            timeout=timeout,
            kwargs={"row_factory": dict_row, "connect_timeout": int(timeout)},
        )

    @contextmanager
    def _connection(self) -> Iterator[Any]:
        try:
            with self._pool.connection(timeout=self._timeout) as conn:
                yield conn
        except self._db_errors as exc:
            raise DatabaseError("Database connection failed") from exc

    def ping(self) -> None:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()

    def customer_exists(self, customer_id: int) -> bool:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1 FROM customers WHERE id = %s", (customer_id,))
            return cur.fetchone() is not None

    def recipient_belongs_to_customer(self, recipient_id: int, customer_id: int) -> bool:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM recipients WHERE id = %s AND customer_id = %s",
                (recipient_id, customer_id),
            )
            return cur.fetchone() is not None

    def create_transfer(
        self,
        customer_id: int,
        recipient_id: int,
        amount: Decimal,
        fee: Decimal,
        total: Decimal,
    ) -> dict[str, Any]:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status)
                VALUES (%s, %s, %s, %s, %s, 'PENDING')
                RETURNING id, customer_id, recipient_id, amount, fee, total, status, created_at
                """,
                (customer_id, recipient_id, amount, fee, total),
            )
            row = cur.fetchone()
            conn.commit()
            assert row is not None
            return row

    def get_transfer(self, transfer_id: int) -> dict[str, Any] | None:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, customer_id, recipient_id, amount, fee, total, status, created_at
                FROM transfers
                WHERE id = %s
                """,
                (transfer_id,),
            )
            return cur.fetchone()

    def cancel_transfer(self, transfer_id: int) -> tuple[str, dict[str, Any] | None]:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE transfers
                SET status = 'CANCELLED'
                WHERE id = %s AND status = 'PENDING'
                RETURNING id, customer_id, recipient_id, amount, fee, total, status, created_at
                """,
                (transfer_id,),
            )
            updated = cur.fetchone()
            if updated is not None:
                conn.commit()
                return "cancelled", updated

            cur.execute("SELECT id, status FROM transfers WHERE id = %s", (transfer_id,))
            existing = cur.fetchone()
            conn.commit()
            if existing is None:
                return "not_found", None
            return "conflict", existing

    def list_customer_transfers(
        self, customer_id: int, status: str | None = None
    ) -> list[dict[str, Any]]:
        with self._connection() as conn, conn.cursor() as cur:
            if status:
                cur.execute(
                    """
                    SELECT id, customer_id, recipient_id, amount, fee, total, status, created_at
                    FROM transfers
                    WHERE customer_id = %s AND status = %s
                    ORDER BY created_at DESC, id DESC
                    """,
                    (customer_id, status),
                )
            else:
                cur.execute(
                    """
                    SELECT id, customer_id, recipient_id, amount, fee, total, status, created_at
                    FROM transfers
                    WHERE customer_id = %s
                    ORDER BY created_at DESC, id DESC
                    """,
                    (customer_id,),
                )
            return list(cur.fetchall())

    def list_customers_with_recipients(self) -> list[dict[str, Any]]:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, full_name, email
                FROM customers
                ORDER BY id ASC
                """
            )
            customers = list(cur.fetchall())
            cur.execute(
                """
                SELECT id, customer_id, full_name, country
                FROM recipients
                ORDER BY id ASC
                """
            )
            recipients = list(cur.fetchall())

        by_customer: dict[int, list[dict[str, Any]]] = {c["id"]: [] for c in customers}
        for r in recipients:
            if r["customer_id"] in by_customer:
                by_customer[r["customer_id"]].append(
                    {
                        "id": r["id"],
                        "fullName": r["full_name"],
                        "country": r["country"],
                    }
                )

        return [
            {
                "id": c["id"],
                "fullName": c["full_name"],
                "email": c["email"],
                "recipients": by_customer[c["id"]],
            }
            for c in customers
        ]

    def close(self) -> None:
        self._pool.close()
