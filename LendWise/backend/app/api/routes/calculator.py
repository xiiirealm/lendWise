"""API routes for loan EMI and affordability calculations."""

from fastapi import APIRouter, HTTPException, status

from app.schemas.calculator import LoanCalculationRequest, LoanCalculationResponse
from app.services.financial_service import assess_loan

router = APIRouter(prefix="/api/v1/calculator", tags=["calculator"])


@router.post(
    "/loan",
    response_model=LoanCalculationResponse,
    status_code=status.HTTP_200_OK,
    summary="Calculate loan EMI and affordability assessment",
)
def calculate_loan(payload: LoanCalculationRequest) -> LoanCalculationResponse:
    """Compute EMI, repayment totals, DTI ratios, disposable income, and affordability."""
    try:
        return assess_loan(payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
