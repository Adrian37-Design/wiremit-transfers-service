from typing import Any

from flask import Blueprint, current_app, jsonify, render_template, request

from app.db import DatabaseError, TransferRepository
from app.fees import calculate_transfer_amounts

api = Blueprint("api", __name__)

VALID_STATUSES = frozenset({"PENDING", "PAID", "FAILED", "CANCELLED"})


def _repo() -> TransferRepository:
    return current_app.extensions["repo"]


def _parse_positive_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field_name} must be a positive integer")
    return value


def serialize_transfer(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "customerId": row["customer_id"],
        "recipientId": row["recipient_id"],
        "amount": f"{row['amount']:.2f}",
        "fee": f"{row['fee']:.2f}",
        "total": f"{row['total']:.2f}",
        "status": row["status"],
        "createdAt": row["created_at"].isoformat(),
    }


@api.get("/")
def index():
    return render_template("index.html")


@api.get("/customers")
def list_customers():
    return jsonify({"customers": _repo().list_customers_with_recipients()}), 200


@api.get("/health")
def health():
    try:
        _repo().ping()
    except DatabaseError:
        current_app.logger.exception("Health check failed: database unreachable")
        return jsonify({"status": "error", "detail": "Database unreachable"}), 503
    return jsonify({"status": "ok"}), 200


@api.post("/transfers")
def create_transfer():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    missing = [key for key in ("customerId", "recipientId", "amount") if key not in data]
    if missing:
        return jsonify({"error": f"Missing required field(s): {', '.join(missing)}"}), 400

    try:
        customer_id = _parse_positive_int(data["customerId"], "customerId")
        recipient_id = _parse_positive_int(data["recipientId"], "recipientId")
        amount, fee, total = calculate_transfer_amounts(data["amount"])
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    repo = _repo()
    if not repo.customer_exists(customer_id):
        return jsonify({"error": f"Customer {customer_id} does not exist"}), 400

    if not repo.recipient_belongs_to_customer(recipient_id, customer_id):
        return (
            jsonify(
                {"error": f"Recipient {recipient_id} does not belong to customer {customer_id}"}
            ),
            400,
        )

    transfer = repo.create_transfer(
        customer_id=customer_id,
        recipient_id=recipient_id,
        amount=amount,
        fee=fee,
        total=total,
    )
    return jsonify(serialize_transfer(transfer)), 201


@api.get("/transfers/<int:transfer_id>")
def get_transfer(transfer_id: int):
    transfer = _repo().get_transfer(transfer_id)
    if transfer is None:
        return jsonify({"error": f"Transfer {transfer_id} not found"}), 404
    return jsonify(serialize_transfer(transfer)), 200


@api.patch("/transfers/<int:transfer_id>/cancel")
def cancel_transfer(transfer_id: int):
    outcome, row = _repo().cancel_transfer(transfer_id)
    if outcome == "not_found":
        return jsonify({"error": f"Transfer {transfer_id} not found"}), 404
    if outcome == "conflict":
        assert row is not None
        return (
            jsonify(
                {
                    "error": (
                        f"Transfer {transfer_id} cannot be cancelled "
                        f"because its status is {row['status']}"
                    )
                }
            ),
            409,
        )
    assert row is not None
    return jsonify(serialize_transfer(row)), 200


@api.get("/customers/<int:customer_id>/transfers")
def list_customer_transfers(customer_id: int):
    repo = _repo()
    if not repo.customer_exists(customer_id):
        return jsonify({"error": f"Customer {customer_id} not found"}), 404

    raw_status = request.args.get("status")
    status_filter: str | None = None
    if raw_status is not None and raw_status != "":
        normalized = raw_status.strip().upper()
        if normalized not in VALID_STATUSES:
            allowed = ", ".join(sorted(VALID_STATUSES))
            return jsonify({"error": f"Invalid status filter. Allowed values: {allowed}"}), 400
        status_filter = normalized

    transfers = repo.list_customer_transfers(customer_id, status=status_filter)
    return (
        jsonify(
            {
                "customerId": customer_id,
                "count": len(transfers),
                "transfers": [serialize_transfer(item) for item in transfers],
            }
        ),
        200,
    )
