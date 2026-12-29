"""Pydantic request and response schemas for loan calculations."""

from decimal import Decimal
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AffordabilityStatus(str, Enum):
    """Categorical affordability indicator for a proposed loan."""

    AFFORDABLE = "affordable"
    CAUTION = "caution"
    HIGH_RISK = "high_risk"


class LoanCalculationRequest(BaseModel):
    """Input payload for loan EMI and affordability assessment."""

    model_config = ConfigDict(str_strip_whitespace=True)

    principal: Decimal = Field(
        ...,
        gt=0,
        allow_inf_nan=False,
        description="Loan principal amount (must be > 0).",
    )
    annual_interest_rate: Decimal = Field(
        ...,
        ge=0,
        le=100,
        allow_inf_nan=False,
        description="Annual interest rate percentage, e.g. 8.5 for 8.5%.",
    )
    tenure_months: int = Field(
        ...,
        gt=0,
        le=600,
        description="Loan repayment tenure in months (1 to 600).",
    )
    monthly_income: Decimal = Field(
        ...,
        gt=0,
        allow_inf_nan=False,
        description="Gross monthly income (must be > 0).",
    )
    existing_monthly_debt: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        allow_inf_nan=False,
        description="Total existing monthly debt obligations.",
    )
    monthly_living_expenses: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        allow_inf_nan=False,
        description="Recurring non-debt monthly living expenses.",
    )

    @field_validator(
        "principal",
        "annual_interest_rate",
        "monthly_income",
        "existing_monthly_debt",
        "monthly_living_expenses",
        "tenure_months",
        mode="before",
    )
    @classmethod
    def reject_booleans(cls, value: Any) -> Any:
        """Prevent booleans from silently coercing into numeric values."""
        if isinstance(value, bool):
            raise ValueError("Boolean values are not allowed for numeric fields.")
        return value


class AffordabilityAssessment(BaseModel):
    """Explainable affordability indicator derived from loan metrics."""

    status: AffordabilityStatus = Field(
        ...,
        description="Overall affordability classification.",
    )
    label: str = Field(
        ...,
        description="Human-readable status label.",
    )
    explanation: str = Field(
        ...,
        description="Concise summary explaining why this rating was assigned.",
    )
    reasons: list[str] = Field(
        default_factory=list,
        description="Specific metric-backed factors behind the assessment.",
    )


class LoanCalculationResponse(BaseModel):
    """Complete loan repayment and affordability assessment response."""

    principal: Decimal
    annual_interest_rate: Decimal
    tenure_months: int
    monthly_emi: Decimal
    total_repayment: Decimal
    total_interest: Decimal
    monthly_income: Decimal
    existing_monthly_debt: Decimal
    monthly_living_expenses: Decimal
    total_monthly_debt: Decimal
    existing_dti_percent: Decimal
    projected_dti_percent: Decimal
    disposable_income: Decimal
    affordability: AffordabilityAssessment
