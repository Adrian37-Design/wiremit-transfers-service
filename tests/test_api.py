from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest

from app import create_app
from app.db import DatabaseError


class InMemoryTransferRepository:
    def __init__(self, healthy: bool = True) -> None:
        self.healthy = healthy
        self.customers = {1, 2, 3}
        self.recipients = {
            1: 1,
            2: 1,
            3: 2,
        }
        now = datetime.now(timezone.utc)
        self.transfers: dict[int, dict[str, Any]] = {
            1: {
                "id": 1,
                "customer_id": 1,
                "recipient_id": 1,
                "amount": Decimal("100.00"),
                "fee": Decimal("3.00"),
                "total": Decimal("103.00"),
                "status": "PAID",
                "created_at": now - timedelta(hours=3),
            },
            2: {
                "id": 2,
                "customer_id": 1,
                "recipient_id": 2,
                "amount": Decimal("50.00"),
                "fee": Decimal("2.00"),
                "total": Decimal("52.00"),
                "status": "PENDING",
                "created_at": now - timedelta(hours=1),
            },
            3: {
                "id": 3,
                "customer_id": 2,
                "recipient_id": 3,
                "amount": Decimal("200.00"),
                "fee": Decimal("6.00"),
                "total": Decimal("206.00"),
                "status": "FAILED",
                "created_at": now - timedelta(minutes=30),
            },
        }
        self._next_id = 4

    def ping(self) -> None:
        if not self.healthy:
            raise DatabaseError("Database connection failed")

    def customer_exists(self, customer_id: int) -> bool:
        return customer_id in self.customers

    def recipient_belongs_to_customer(self, recipient_id: int, customer_id: int) -> bool:
        return self.recipients.get(recipient_id) == customer_id

    def create_transfer(
        self,
        customer_id: int,
        recipient_id: int,
        amount: Decimal,
        fee: Decimal,
        total: Decimal,
    ) -> dict[str, Any]:
        row = {
            "id": self._next_id,
            "customer_id": customer_id,
            "recipient_id": recipient_id,
            "amount": amount,
            "fee": fee,
            "total": total,
            "status": "PENDING",
            "created_at": datetime.now(timezone.utc),
        }
        self.transfers[self._next_id] = row
        self._next_id += 1
        return row

    def get_transfer(self, transfer_id: int) -> dict[str, Any] | None:
        return self.transfers.get(transfer_id)

    def cancel_transfer(self, transfer_id: int) -> tuple[str, dict[str, Any] | None]:
        row = self.transfers.get(transfer_id)
        if row is None:
            return "not_found", None
        if row["status"] != "PENDING":
            return "conflict", {"id": row["id"], "status": row["status"]}
        row["status"] = "CANCELLED"
        return "cancelled", row

    def list_customer_transfers(
        self, customer_id: int, status: str | None = None
    ) -> list[dict[str, Any]]:
        rows = [
            t
            for t in self.transfers.values()
            if t["customer_id"] == customer_id and (status is None or t["status"] == status)
        ]
        return sorted(rows, key=lambda t: (t["created_at"], t["id"]), reverse=True)

    def list_customers_with_recipients(self) -> list[dict[str, Any]]:
        return [
            {
                "id": cid,
                "fullName": f"Customer {cid}",
                "email": f"customer{cid}@example.com",
                "recipients": [
                    {"id": rid, "fullName": f"Recipient {rid}", "country": "Zimbabwe"}
                    for rid, owner in self.recipients.items()
                    if owner == cid
                ],
            }
            for cid in sorted(self.customers)
        ]

    def close(self) -> None:
        return None


@pytest.fixture()
def repo() -> InMemoryTransferRepository:
    return InMemoryTransferRepository()


@pytest.fixture()
def client(repo: InMemoryTransferRepository):
    app = create_app(repository=repo)
    app.config["TESTING"] = True
    return app.test_client()


def test_health_ok(client) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_health_returns_503_when_db_unreachable(repo: InMemoryTransferRepository) -> None:
    repo.healthy = False
    client = create_app(repository=repo).test_client()
    response = client.get("/health")
    assert response.status_code == 503
    assert response.get_json()["status"] == "error"


def test_create_transfer_success(client) -> None:
    response = client.post(
        "/transfers",
        json={"customerId": 1, "recipientId": 2, "amount": 100.0},
    )
    assert response.status_code == 201
    body = response.get_json()
    assert body["customerId"] == 1
    assert body["recipientId"] == 2
    assert body["amount"] == "100.00"
    assert body["fee"] == "3.00"
    assert body["total"] == "103.00"
    assert body["status"] == "PENDING"
    assert "createdAt" in body


def test_create_transfer_applies_minimum_fee(client) -> None:
    response = client.post(
        "/transfers",
        json={"customerId": 1, "recipientId": 1, "amount": 10},
    )
    assert response.status_code == 201
    body = response.get_json()
    assert body["amount"] == "10.00"
    assert body["fee"] == "2.00"
    assert body["total"] == "12.00"


@pytest.mark.parametrize(
    "payload",
    [
        {"customerId": 1, "recipientId": 1, "amount": 9.99},
        {"customerId": 1, "recipientId": 1, "amount": 1000.01},
        {"customerId": 1, "recipientId": 1, "amount": 25.123},
        {"customerId": 1, "recipientId": 1, "amount": "not-a-number"},
        {"customerId": 999, "recipientId": 1, "amount": 50},
        {"customerId": 1, "recipientId": 3, "amount": 50},
        {"customerId": True, "recipientId": 1, "amount": 50},
        {"customerId": 1, "amount": 50},
    ],
)
def test_create_transfer_invalid_input(client, payload: dict[str, Any]) -> None:
    response = client.post("/transfers", json=payload)
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_create_transfer_invalid_json(client) -> None:
    response = client.post("/transfers", data="not json", content_type="text/plain")
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_get_transfer_found_and_not_found(client) -> None:
    ok_resp = client.get("/transfers/1")
    assert ok_resp.status_code == 200
    assert ok_resp.get_json()["id"] == 1

    missing_resp = client.get("/transfers/999")
    assert missing_resp.status_code == 404


def test_cancel_pending_transfer_succeeds_then_conflicts(client) -> None:
    first = client.patch("/transfers/2/cancel")
    assert first.status_code == 200
    assert first.get_json()["status"] == "CANCELLED"

    second = client.patch("/transfers/2/cancel")
    assert second.status_code == 409


def test_cancel_non_pending_transfer_returns_409(client) -> None:
    paid_resp = client.patch("/transfers/1/cancel")
    assert paid_resp.status_code == 409

    failed_resp = client.patch("/transfers/3/cancel")
    assert failed_resp.status_code == 409


def test_cancel_missing_transfer_returns_404(client) -> None:
    response = client.patch("/transfers/999/cancel")
    assert response.status_code == 404


def test_list_customer_transfers_newest_first_and_status_filter(client) -> None:
    response = client.get("/customers/1/transfers")
    assert response.status_code == 200
    body = response.get_json()
    assert body["customerId"] == 1
    assert [t["id"] for t in body["transfers"]] == [2, 1]

    filtered = client.get("/customers/1/transfers?status=pending")
    assert filtered.status_code == 200
    assert [t["id"] for t in filtered.get_json()["transfers"]] == [2]


def test_list_customer_transfers_empty_for_customer_without_transfers(client) -> None:
    response = client.get("/customers/3/transfers")
    assert response.status_code == 200
    assert response.get_json()["transfers"] == []


def test_list_customer_transfers_invalid_status_and_unknown_customer(client) -> None:
    bad_status = client.get("/customers/1/transfers?status=UNKNOWN")
    assert bad_status.status_code == 400

    unknown_customer = client.get("/customers/999/transfers")
    assert unknown_customer.status_code == 404


def test_index_page_and_customers_endpoint(client) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert b"Wiremit Transfers" in page.data

    customers = client.get("/customers")
    assert customers.status_code == 200
    body = customers.get_json()
    assert len(body["customers"]) == 3
    assert body["customers"][0]["recipients"][0]["id"] == 1
