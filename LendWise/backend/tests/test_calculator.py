"""Unit and API tests for LendWise loan calculator."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas.calculator import AffordabilityStatus, LoanCalculationRequest
from app.services.financial_service import (
    assess_loan,
    calculate_disposable_income,
    calculate_dti_percent,
    calculate_total_interest,
    calculate_total_repayment,
    generate_affordability_indicator,
)
from app.tools.emi_calculator import calculate_emi

client = TestClient(app)


class TestCalculateEMI:
    def test_standard_loan_emi(self):
        emi = calculate_emi(
            principal=Decimal("100000"),
            annual_interest_rate=Decimal("12"),
            tenure_months=12,
        )
        assert emi == Decimal("8884.88")

    def test_medium_tenure_loan_emi(self):
        emi = calculate_emi(
            principal="500000",
            annual_interest_rate="10",
            tenure_months=60,
        )
        assert emi == Decimal("10623.52")

    def test_long_tenure_mortgage_emi(self):
        emi = calculate_emi(
            principal=Decimal("300000"),
            annual_interest_rate=Decimal("6.5"),
            tenure_months=360,
        )
        assert emi == Decimal("1896.20")

    def test_zero_interest_exact_division(self):
        emi = calculate_emi(
            principal=Decimal("12000"),
            annual_interest_rate=Decimal("0"),
            tenure_months=12,
        )
        assert emi == Decimal("1000.00")

    def test_zero_interest_rounding(self):
        emi = calculate_emi(
            principal=Decimal("1000"),
            annual_interest_rate=Decimal("0"),
            tenure_months=3,
        )
        assert emi == Decimal("333.33")

    @pytest.mark.parametrize(
        "principal,rate,tenure",
        [
            (Decimal("0"), Decimal("10"), 12),
            (Decimal("-5000"), Decimal("10"), 12),
            (Decimal("10000"), Decimal("-1"), 12),
            (Decimal("10000"), Decimal("10"), 0),
            (Decimal("10000"), Decimal("10"), -6),
            (Decimal("10000"), Decimal("10"), 12.5),
            (Decimal("10000"), Decimal("10"), True),
            (True, Decimal("10"), 12),
            (Decimal("NaN"), Decimal("10"), 12),
            (Decimal("10000"), Decimal("Infinity"), 12),
            ("invalid", Decimal("10"), 12),
        ],
    )
    def test_invalid_inputs_raise_value_error(self, principal, rate, tenure):
        with pytest.raises(ValueError):
            calculate_emi(principal, rate, tenure)


class TestFinancialService:
    def test_total_repayment_and_interest(self):
        emi = calculate_emi(Decimal("100000"), Decimal("12"), 12)
        total_repayment = calculate_total_repayment(emi, 12)
        total_interest = calculate_total_interest(total_repayment, Decimal("100000"))

        assert total_repayment == Decimal("106618.56")
        assert total_interest == Decimal("6618.56")

    def test_zero_interest_rounding_never_produces_negative_interest(self):
        emi = calculate_emi(Decimal("1000"), Decimal("0"), 3)
        total_repayment = calculate_total_repayment(emi, 3)
        total_interest = calculate_total_interest(total_repayment, Decimal("1000"))

        assert total_repayment == Decimal("999.99")
        assert total_interest == Decimal("0.00")

    def test_dti_calculations(self):
        assert calculate_dti_percent(Decimal("0"), Decimal("10000")) == Decimal("0.00")
        assert calculate_dti_percent(Decimal("1500"), Decimal("6000")) == Decimal("25.00")
        assert calculate_dti_percent(Decimal("2000"), Decimal("6000")) == Decimal("33.33")

    def test_dti_invalid_inputs(self):
        with pytest.raises(ValueError):
            calculate_dti_percent(Decimal("-100"), Decimal("5000"))
        with pytest.raises(ValueError):
            calculate_dti_percent(Decimal("1000"), Decimal("0"))
        with pytest.raises(ValueError):
            calculate_dti_percent(Decimal("1000"), Decimal("-5000"))

    def test_disposable_income_positive_and_deficit(self):
        surplus = calculate_disposable_income(
            monthly_income=Decimal("10000"),
            existing_monthly_debt=Decimal("1500"),
            new_emi=Decimal("1200"),
            monthly_living_expenses=Decimal("2500"),
        )
        assert surplus == Decimal("4800.00")

        deficit = calculate_disposable_income(
            monthly_income=Decimal("3000"),
            existing_monthly_debt=Decimal("1500"),
            new_emi=Decimal("1200"),
            monthly_living_expenses=Decimal("800"),
        )
        assert deficit == Decimal("-500.00")

    def test_affordability_indicator_statuses(self):
        affordable = generate_affordability_indicator(
            existing_dti_percent=Decimal("10.00"),
            projected_dti_percent=Decimal("28.00"),
            disposable_income=Decimal("4000.00"),
            monthly_income=Decimal("10000.00"),
        )
        assert affordable.status == AffordabilityStatus.AFFORDABLE
        assert affordable.explanation
        assert len(affordable.reasons) >= 2

        caution_dti = generate_affordability_indicator(
            existing_dti_percent=Decimal("20.00"),
            projected_dti_percent=Decimal("42.00"),
            disposable_income=Decimal("3000.00"),
            monthly_income=Decimal("10000.00"),
        )
        assert caution_dti.status == AffordabilityStatus.CAUTION

        caution_buffer = generate_affordability_indicator(
            existing_dti_percent=Decimal("10.00"),
            projected_dti_percent=Decimal("30.00"),
            disposable_income=Decimal("1500.00"),
            monthly_income=Decimal("10000.00"),
        )
        assert caution_buffer.status == AffordabilityStatus.CAUTION

        high_risk_dti = generate_affordability_indicator(
            existing_dti_percent=Decimal("30.00"),
            projected_dti_percent=Decimal("55.00"),
            disposable_income=Decimal("2500.00"),
            monthly_income=Decimal("10000.00"),
        )
        assert high_risk_dti.status == AffordabilityStatus.HIGH_RISK

        high_risk_deficit = generate_affordability_indicator(
            existing_dti_percent=Decimal("10.00"),
            projected_dti_percent=Decimal("35.00"),
            disposable_income=Decimal("-200.00"),
            monthly_income=Decimal("5000.00"),
        )
        assert high_risk_deficit.status == AffordabilityStatus.HIGH_RISK

    def test_assess_loan_preserves_fractional_interest_rate(self):
        request = LoanCalculationRequest(
            principal=Decimal("100000"),
            annual_interest_rate=Decimal("8.125"),
            tenure_months=12,
            monthly_income=Decimal("40000"),
            existing_monthly_debt=Decimal("2000"),
            monthly_living_expenses=Decimal("8000"),
        )
        result = assess_loan(request)

        assert result.annual_interest_rate == Decimal("8.125")
        assert result.existing_dti_percent == Decimal("5.00")
        assert result.total_monthly_debt == result.existing_monthly_debt + result.monthly_emi
        assert result.disposable_income == (
            result.monthly_income
            - result.existing_monthly_debt
            - result.monthly_emi
            - result.monthly_living_expenses
        )


class TestCalculatorAPI:
    def test_existing_root_and_health_endpoints(self):
        home_resp = client.get("/")
        assert home_resp.status_code == 200
        assert home_resp.json() == {"message": "Welcome to LendWise", "status": "running"}

        health_resp = client.get("/health")
        assert health_resp.status_code == 200
        assert health_resp.json() == {"status": "healthy"}

    def test_calculate_loan_endpoint_success(self):
        payload = {
            "principal": 100000,
            "annual_interest_rate": 12,
            "tenure_months": 12,
            "monthly_income": 50000,
            "existing_monthly_debt": 5000,
            "monthly_living_expenses": 10000,
        }
        response = client.post("/api/v1/calculator/loan", json=payload)
        assert response.status_code == 200

        data = response.json()
        assert Decimal(data["monthly_emi"]) == Decimal("8884.88")
        assert Decimal(data["total_repayment"]) == Decimal("106618.56")
        assert Decimal(data["total_interest"]) == Decimal("6618.56")
        assert Decimal(data["existing_dti_percent"]) == Decimal("10.00")
        assert Decimal(data["total_monthly_debt"]) == Decimal("13884.88")
        assert Decimal(data["projected_dti_percent"]) == Decimal("27.77")
        assert Decimal(data["disposable_income"]) == Decimal("26115.12")
        assert data["affordability"]["status"] == "affordable"
        assert data["affordability"]["explanation"]
        assert len(data["affordability"]["reasons"]) >= 2

    def test_calculate_loan_endpoint_zero_interest(self):
        payload = {
            "principal": 12000,
            "annual_interest_rate": 0,
            "tenure_months": 12,
            "monthly_income": 5000,
        }
        response = client.post("/api/v1/calculator/loan", json=payload)
        assert response.status_code == 200

        data = response.json()
        assert Decimal(data["monthly_emi"]) == Decimal("1000.00")
        assert Decimal(data["total_repayment"]) == Decimal("12000.00")
        assert Decimal(data["total_interest"]) == Decimal("0.00")
        assert Decimal(data["existing_dti_percent"]) == Decimal("0.00")
        assert Decimal(data["projected_dti_percent"]) == Decimal("20.00")
        assert Decimal(data["disposable_income"]) == Decimal("4000.00")

    @pytest.mark.parametrize(
        "payload",
        [
            {
                "principal": -1000,
                "annual_interest_rate": 10,
                "tenure_months": 12,
                "monthly_income": 5000,
            },
            {
                "principal": 10000,
                "annual_interest_rate": -5,
                "tenure_months": 12,
                "monthly_income": 5000,
            },
            {
                "principal": 10000,
                "annual_interest_rate": 10,
                "tenure_months": 0,
                "monthly_income": 5000,
            },
            {
                "principal": 10000,
                "annual_interest_rate": 10,
                "tenure_months": 12.5,
                "monthly_income": 5000,
            },
            {
                "principal": 10000,
                "annual_interest_rate": 10,
                "tenure_months": True,
                "monthly_income": 5000,
            },
            {
                "principal": 10000,
                "annual_interest_rate": 10,
                "tenure_months": 12,
                "monthly_income": 0,
            },
            {
                "principal": 10000,
                "annual_interest_rate": 10,
                "tenure_months": 12,
            },
        ],
    )
    def test_calculate_loan_endpoint_invalid_payloads(self, payload):
        response = client.post("/api/v1/calculator/loan", json=payload)
        assert response.status_code == 422
