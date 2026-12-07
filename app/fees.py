from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

FEE_RATE = Decimal("0.03")
MIN_FEE = Decimal("2.00")
MIN_AMOUNT = Decimal("10.00")
MAX_AMOUNT = Decimal("1000.00")
CENT = Decimal("0.01")


def parse_amount(value: Decimal | int | float | str) -> Decimal:
    if (
        isinstance(value, bool)
        or value is None
        or not isinstance(value, (Decimal, int, float, str))
    ):
        raise ValueError("Amount must be a valid number")

    raw = value.strip() if isinstance(value, str) else str(value)
    if not raw:
        raise ValueError("Amount must be a valid number")

    try:
        amount = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError("Amount must be a valid number") from exc

    if not amount.is_finite():
        raise ValueError("Amount must be a finite number")

    quantized = amount.quantize(CENT, rounding=ROUND_HALF_UP)
    if amount != quantized:
        raise ValueError("Amount must have at most 2 decimal places")

    return quantized


def validate_transfer_amount(value: Decimal | int | float | str) -> Decimal:
    amount = parse_amount(value)
    if amount < MIN_AMOUNT or amount > MAX_AMOUNT:
        raise ValueError("Amount must be between 10.00 and 1000.00 USD")
    return amount


def calculate_fee(amount: Decimal | int | float | str) -> Decimal:
    validated = validate_transfer_amount(amount)
    percentage_fee = (validated * FEE_RATE).quantize(CENT, rounding=ROUND_HALF_UP)
    return max(percentage_fee, MIN_FEE)


def calculate_transfer_amounts(
    amount: Decimal | int | float | str,
) -> tuple[Decimal, Decimal, Decimal]:
    validated = validate_transfer_amount(amount)
    fee = calculate_fee(validated)
    return validated, fee, validated + fee
