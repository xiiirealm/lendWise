"""EMI calculation utilities using Decimal arithmetic."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

ZERO = Decimal("0")
ONE = Decimal("1")
TWELVE = Decimal("12")
HUNDRED = Decimal("100")
CURRENCY_QUANT = Decimal("0.01")
CALCULATION_PRECISION = 34

DecimalInput = Decimal | int | str | float


def to_decimal(value: DecimalInput, field_name: str) -> Decimal:
    """Convert a numeric value to a finite Decimal without binary float drift."""
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a numeric value, not a boolean.")

    try:
        if isinstance(value, Decimal):
            decimal_value = value
        elif isinstance(value, float):
            decimal_value = Decimal(str(value))
        elif isinstance(value, (int, str)):
            decimal_value = Decimal(value)
        else:
            raise ValueError(f"{field_name} must be a numeric value.")
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field_name} must be a valid decimal number.") from exc

    if not decimal_value.is_finite():
        raise ValueError(f"{field_name} must be a finite number.")

    return decimal_value


def round_currency(value: Decimal) -> Decimal:
    """Round a Decimal monetary or percentage value to 2 decimal places."""
    return value.quantize(CURRENCY_QUANT, rounding=ROUND_HALF_UP)


def calculate_emi(
    principal: DecimalInput,
    annual_interest_rate: DecimalInput,
    tenure_months: int,
) -> Decimal:
    """Calculate the Equated Monthly Installment (EMI) for a loan.

    Args:
        principal: Total loan amount borrowed (must be > 0).
        annual_interest_rate: Annual interest rate as a percentage, e.g. 8.5
            for 8.5% (must be >= 0).
        tenure_months: Number of monthly repayment installments (int > 0).

    Returns:
        Monthly EMI rounded to 2 decimal places using ROUND_HALF_UP.
    """
    principal_dec = to_decimal(principal, "principal")
    rate_dec = to_decimal(annual_interest_rate, "annual_interest_rate")

    if principal_dec <= ZERO:
        raise ValueError("principal must be greater than zero.")
    if rate_dec < ZERO:
        raise ValueError("annual_interest_rate cannot be negative.")
    if isinstance(tenure_months, bool) or not isinstance(tenure_months, int):
        raise ValueError("tenure_months must be an integer.")
    if tenure_months <= 0:
        raise ValueError("tenure_months must be greater than zero.")

    months_dec = Decimal(tenure_months)

    with localcontext() as ctx:
        ctx.prec = CALCULATION_PRECISION

        if rate_dec == ZERO:
            return round_currency(principal_dec / months_dec)

        monthly_rate = (rate_dec / HUNDRED) / TWELVE
        compounding_factor = (ONE + monthly_rate) ** tenure_months
        denominator = compounding_factor - ONE

        if denominator == ZERO:
            return round_currency(principal_dec / months_dec)

        emi = principal_dec * monthly_rate * compounding_factor / denominator
        return round_currency(emi)
