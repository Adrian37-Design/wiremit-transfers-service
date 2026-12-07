import os
from pathlib import Path

import pytest

from app import create_app
from app.db import PostgresTransferRepository

ROOT = Path(__file__).resolve().parent.parent
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TEST_DATABASE_URL to run PostgreSQL integration tests",
)


@pytest.fixture()
def pg_repo():
    psycopg = pytest.importorskip("psycopg")
    with psycopg.connect(TEST_DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS transfers, recipients, customers CASCADE")
            cur.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
            cur.execute((ROOT / "seed.sql").read_text(encoding="utf-8"))
        conn.commit()

    repo = PostgresTransferRepository(TEST_DATABASE_URL)
    yield repo
    repo.close()


def test_postgres_end_to_end_transfer_lifecycle(pg_repo: PostgresTransferRepository) -> None:
    client = create_app(repository=pg_repo).test_client()

    health = client.get("/health")
    assert health.status_code == 200
    assert health.get_json() == {"status": "ok"}

    created = client.post(
        "/transfers",
        json={"customerId": 1, "recipientId": 2, "amount": 66.67},
    )
    assert created.status_code == 201
    transfer = created.get_json()
    assert transfer["fee"] == "2.00"
    assert transfer["total"] == "68.67"
    assert transfer["status"] == "PENDING"

    fetched = client.get(f"/transfers/{transfer['id']}")
    assert fetched.status_code == 200
    assert fetched.get_json()["id"] == transfer["id"]

    cancelled = client.patch(f"/transfers/{transfer['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.get_json()["status"] == "CANCELLED"

    conflict = client.patch(f"/transfers/{transfer['id']}/cancel")
    assert conflict.status_code == 409

    listed = client.get("/customers/1/transfers?status=CANCELLED")
    assert listed.status_code == 200
    ids = [t["id"] for t in listed.get_json()["transfers"]]
    assert transfer["id"] in ids


def test_reporting_queries_against_seed_data(pg_repo: PostgresTransferRepository) -> None:
    psycopg = pytest.importorskip("psycopg")
    from psycopg.rows import dict_row

    sql_text = (ROOT / "queries.sql").read_text(encoding="utf-8")
    statements = [stmt.strip() for stmt in sql_text.split(";") if stmt.strip()]
    assert len(statements) == 3

    with psycopg.connect(TEST_DATABASE_URL, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(statements[0])
            stale_pending = cur.fetchall()

            cur.execute(statements[1])
            monthly_totals = cur.fetchall()

            cur.execute(statements[2])
            inactive_customers = cur.fetchall()

    assert [row["transfer_id"] for row in stale_pending] == [7, 3, 11]
    assert [row["customer_name"] for row in monthly_totals] == [
        "Farai Ndlovu",
        "Rumbidzai Chikwanda",
        "Tatenda Moyo",
    ]
    assert [row["customer_id"] for row in inactive_customers] == [4]
