from decimal import Decimal

import pytest

from app.fees import calculate_fee, calculate_transfer_amounts


@pytest.mark.parametrize(
    ("amount", "expected_fee"),
    [
        (Decimal("10.00"), Decimal("2.00")),
        (Decimal("50.00"), Decimal("2.00")),
        (Decimal("66.67"), Decimal("2.00")),
        (Decimal("100.00"), Decimal("3.00")),
        (Decimal("1000.00"), Decimal("30.00")),
    ],
)
def test_calculate_fee_brief_cases(amount: Decimal, expected_fee: Decimal) -> None:
    assert calculate_fee(amount) == expected_fee


@pytest.mark.parametrize(
    ("amount", "expected_fee"),
    [
        (10, Decimal("2.00")),
        (66.66, Decimal("2.00")),
        ("66.67", Decimal("2.00")),
        ("66.84", Decimal("2.01")),
        ("100.50", Decimal("3.02")),
        (500.0, Decimal("15.00")),
    ],
)
def test_calculate_fee_rounding_and_types(amount, expected_fee: Decimal) -> None:
    assert calculate_fee(amount) == expected_fee


def test_calculate_transfer_amounts() -> None:
    amount, fee, total = calculate_transfer_amounts("100.00")
    assert amount == Decimal("100.00")
    assert fee == Decimal("3.00")
    assert total == Decimal("103.00")


@pytest.mark.parametrize(
    "invalid_amount",
    [
        0,
        -50,
        9.99,
        1000.01,
        "10.123",
        "",
        "abc",
        None,
        True,
        False,
        float("nan"),
        float("inf"),
    ],
)
def test_calculate_fee_rejects_invalid_amounts(invalid_amount) -> None:
    with pytest.raises(ValueError):
        calculate_fee(invalid_amount)
