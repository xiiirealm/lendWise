"""Financial calculation services for loan affordability assessment."""

from decimal import Decimal, localcontext

from app.schemas.calculator import (
    AffordabilityAssessment,
    AffordabilityStatus,
    LoanCalculationRequest,
    LoanCalculationResponse,
)
from app.tools.emi_calculator import (
    CALCULATION_PRECISION,
    DecimalInput,
    HUNDRED,
    ZERO,
    calculate_emi,
    round_currency,
    to_decimal,
)

DTI_AFFORDABLE_MAX = Decimal("36.00")
DTI_CAUTION_MAX = Decimal("50.00")
DISPOSABLE_INCOME_HEALTHY_RATIO = Decimal("20.00")
ZERO_CURRENCY = Decimal("0.00")


def calculate_total_repayment(
    monthly_emi: DecimalInput,
    tenure_months: int,
) -> Decimal:
    """Calculate total repayment across the full loan tenure."""
    emi_dec = to_decimal(monthly_emi, "monthly_emi")
    if emi_dec < ZERO:
        raise ValueError("monthly_emi cannot be negative.")
    if isinstance(tenure_months, bool) or not isinstance(tenure_months, int):
        raise ValueError("tenure_months must be an integer.")
    if tenure_months <= 0:
        raise ValueError("tenure_months must be greater than zero.")

    return round_currency(emi_dec * Decimal(tenure_months))


def calculate_total_interest(
    total_repayment: DecimalInput,
    principal: DecimalInput,
) -> Decimal:
    """Calculate total interest paid over the loan tenure.

    Clamps to 0.00 if rounding a zero-interest EMI produces a fraction of a cent
    below the original principal.
    """
    repayment_dec = to_decimal(total_repayment, "total_repayment")
    principal_dec = to_decimal(principal, "principal")

    if repayment_dec < ZERO:
        raise ValueError("total_repayment cannot be negative.")
    if principal_dec <= ZERO:
        raise ValueError("principal must be greater than zero.")

    interest = round_currency(repayment_dec - principal_dec)
    return max(ZERO_CURRENCY, interest)


def calculate_dti_percent(
    monthly_debt: DecimalInput,
    monthly_income: DecimalInput,
) -> Decimal:
    """Calculate debt-to-income (DTI) ratio as a percentage."""
    debt_dec = to_decimal(monthly_debt, "monthly_debt")
    income_dec = to_decimal(monthly_income, "monthly_income")

    if debt_dec < ZERO:
        raise ValueError("monthly_debt cannot be negative.")
    if income_dec <= ZERO:
        raise ValueError("monthly_income must be greater than zero.")

    with localcontext() as ctx:
        ctx.prec = CALCULATION_PRECISION
        ratio = (debt_dec / income_dec) * HUNDRED
        return round_currency(ratio)


def calculate_disposable_income(
    monthly_income: DecimalInput,
    existing_monthly_debt: DecimalInput,
    new_emi: DecimalInput,
    monthly_living_expenses: DecimalInput = ZERO,
) -> Decimal:
    """Calculate remaining monthly disposable income after obligations."""
    income_dec = to_decimal(monthly_income, "monthly_income")
    existing_debt_dec = to_decimal(existing_monthly_debt, "existing_monthly_debt")
    emi_dec = to_decimal(new_emi, "new_emi")
    expenses_dec = to_decimal(monthly_living_expenses, "monthly_living_expenses")

    if income_dec <= ZERO:
        raise ValueError("monthly_income must be greater than zero.")
    if existing_debt_dec < ZERO:
        raise ValueError("existing_monthly_debt cannot be negative.")
    if emi_dec < ZERO:
        raise ValueError("new_emi cannot be negative.")
    if expenses_dec < ZERO:
        raise ValueError("monthly_living_expenses cannot be negative.")

    return round_currency(income_dec - existing_debt_dec - emi_dec - expenses_dec)


def generate_affordability_indicator(
    existing_dti_percent: Decimal,
    projected_dti_percent: Decimal,
    disposable_income: Decimal,
    monthly_income: Decimal,
) -> AffordabilityAssessment:
    """Generate an explainable affordability rating from DTI and cash-flow metrics."""
    income_dec = to_decimal(monthly_income, "monthly_income")
    if income_dec <= ZERO:
        raise ValueError("monthly_income must be greater than zero.")

    with localcontext() as ctx:
        ctx.prec = CALCULATION_PRECISION
        disposable_ratio = round_currency((disposable_income / income_dec) * HUNDRED)

    dti_increase = round_currency(projected_dti_percent - existing_dti_percent)
    reasons: list[str] = [
        (
            f"Projected DTI increases by {dti_increase:.2f} percentage points "
            f"(from {existing_dti_percent:.2f}% to {projected_dti_percent:.2f}%)."
        ),
        (
            f"Remaining monthly disposable income is {disposable_income:.2f} "
            f"({disposable_ratio:.2f}% of monthly income)."
        ),
    ]

    if disposable_income < ZERO_CURRENCY:
        reasons.append(
            "Monthly obligations and living expenses exceed monthly income, creating a deficit."
        )
        return AffordabilityAssessment(
            status=AffordabilityStatus.HIGH_RISK,
            label="High Risk",
            explanation=(
                f"This loan creates a monthly cash-flow deficit of {abs(disposable_income):.2f} "
                f"and pushes projected DTI to {projected_dti_percent:.2f}%."
            ),
            reasons=reasons,
        )

    if projected_dti_percent > DTI_CAUTION_MAX:
        reasons.append(
            f"Projected DTI exceeds the {DTI_CAUTION_MAX:.0f}% high-risk threshold."
        )
        return AffordabilityAssessment(
            status=AffordabilityStatus.HIGH_RISK,
            label="High Risk",
            explanation=(
                f"Projected DTI of {projected_dti_percent:.2f}% exceeds the "
                f"{DTI_CAUTION_MAX:.0f}% high-risk threshold, indicating heavy debt burden."
            ),
            reasons=reasons,
        )

    if projected_dti_percent > DTI_AFFORDABLE_MAX:
        reasons.append(
            f"Projected DTI is above the {DTI_AFFORDABLE_MAX:.0f}% comfortable guideline "
            f"but within the {DTI_CAUTION_MAX:.0f}% upper limit."
        )
        if disposable_ratio < DISPOSABLE_INCOME_HEALTHY_RATIO:
            reasons.append(
                f"Disposable income cushion is below the {DISPOSABLE_INCOME_HEALTHY_RATIO:.0f}% guideline."
            )
        return AffordabilityAssessment(
            status=AffordabilityStatus.CAUTION,
            label="Caution",
            explanation=(
                f"Projected DTI of {projected_dti_percent:.2f}% is elevated above the "
                f"{DTI_AFFORDABLE_MAX:.0f}% guideline; review monthly buffer before borrowing."
            ),
            reasons=reasons,
        )

    if disposable_ratio < DISPOSABLE_INCOME_HEALTHY_RATIO:
        reasons.append(
            f"Disposable income cushion ({disposable_ratio:.2f}%) is below the "
            f"{DISPOSABLE_INCOME_HEALTHY_RATIO:.0f}% recommended buffer."
        )
        return AffordabilityAssessment(
            status=AffordabilityStatus.CAUTION,
            label="Caution",
            explanation=(
                f"Although projected DTI of {projected_dti_percent:.2f}% is within the "
                f"{DTI_AFFORDABLE_MAX:.0f}% guideline, remaining disposable income is tight "
                f"at {disposable_ratio:.2f}% of monthly income."
            ),
            reasons=reasons,
        )

    reasons.append(
        f"Projected DTI stays within the {DTI_AFFORDABLE_MAX:.0f}% guideline and "
        f"retains at least a {DISPOSABLE_INCOME_HEALTHY_RATIO:.0f}% income buffer."
    )
    return AffordabilityAssessment(
        status=AffordabilityStatus.AFFORDABLE,
        label="Affordable",
        explanation=(
            f"Loan appears affordable with a projected DTI of {projected_dti_percent:.2f}% "
            f"and {disposable_income:.2f} ({disposable_ratio:.2f}% of income) left after obligations."
        ),
        reasons=reasons,
    )


def assess_loan(request: LoanCalculationRequest) -> LoanCalculationResponse:
    """Compute complete repayment metrics and affordability assessment for a loan."""
    principal = round_currency(request.principal)
    annual_rate = request.annual_interest_rate
    monthly_income = round_currency(request.monthly_income)
    existing_debt = round_currency(request.existing_monthly_debt)
    living_expenses = round_currency(request.monthly_living_expenses)

    monthly_emi = calculate_emi(
        principal=request.principal,
        annual_interest_rate=request.annual_interest_rate,
        tenure_months=request.tenure_months,
    )
    total_repayment = calculate_total_repayment(monthly_emi, request.tenure_months)
    total_interest = calculate_total_interest(total_repayment, principal)

    total_monthly_debt = round_currency(existing_debt + monthly_emi)
    existing_dti_percent = calculate_dti_percent(existing_debt, monthly_income)
    projected_dti_percent = calculate_dti_percent(total_monthly_debt, monthly_income)
    disposable_income = calculate_disposable_income(
        monthly_income=monthly_income,
        existing_monthly_debt=existing_debt,
        new_emi=monthly_emi,
        monthly_living_expenses=living_expenses,
    )

    affordability = generate_affordability_indicator(
        existing_dti_percent=existing_dti_percent,
        projected_dti_percent=projected_dti_percent,
        disposable_income=disposable_income,
        monthly_income=monthly_income,
    )

    return LoanCalculationResponse(
        principal=principal,
        annual_interest_rate=annual_rate,
        tenure_months=request.tenure_months,
        monthly_emi=monthly_emi,
        total_repayment=total_repayment,
        total_interest=total_interest,
        monthly_income=monthly_income,
        existing_monthly_debt=existing_debt,
        monthly_living_expenses=living_expenses,
        total_monthly_debt=total_monthly_debt,
        existing_dti_percent=existing_dti_percent,
        projected_dti_percent=projected_dti_percent,
        disposable_income=disposable_income,
        affordability=affordability,
    )
