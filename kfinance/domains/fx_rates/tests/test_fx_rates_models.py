from datetime import date
from decimal import Decimal

from kfinance.domains.fx_rates.fx_rates_models import ExchangeRatePoint, ExchangeRateResponse


class TestExchangeRateResponse:
    api_resp = {
        "base_currency": "EUR",
        "quote_currency": "USD",
        "start_date": "2026-12-01",
        "end_date": "2026-12-03",
        "rates": [
            {"date": "2026-12-01", "rate": "1.0872"},
            {"date": "2026-12-02", "rate": "1.0869"},
            {"date": "2026-12-03", "rate": "1.0854"},
        ],
        "average_rate": "1.0865",
        "errors": [],
    }

    def test_exchange_rate_response_deserialization(self) -> None:
        """
        GIVEN an exchange rate API response
        WHEN we deserialize the response into an ExchangeRateResponse object
        THEN the deserialization succeeds and returns the expected value.
        """
        expected = ExchangeRateResponse(
            base_currency="EUR",
            quote_currency="USD",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 3),
            rates=[
                ExchangeRatePoint(date=date(2026, 12, 1), rate=Decimal("1.0872")),
                ExchangeRatePoint(date=date(2026, 12, 2), rate=Decimal("1.0869")),
                ExchangeRatePoint(date=date(2026, 12, 3), rate=Decimal("1.0854")),
            ],
            average_rate=Decimal("1.0865"),
            errors=[],
        )

        result = ExchangeRateResponse.model_validate(self.api_resp)
        assert result == expected

    def test_exchange_rate_response_without_average(self) -> None:
        """
        GIVEN an exchange rate API response without an average rate
        WHEN we deserialize the response into an ExchangeRateResponse object
        THEN average_rate is None.
        """
        api_resp = {
            "base_currency": "SGD",
            "quote_currency": "USD",
            "start_date": "2026-11-23",
            "end_date": "2026-11-23",
            "rates": [
                {"date": "2026-11-23", "rate": "0.7432"},
            ],
            "errors": [],
        }

        result = ExchangeRateResponse.model_validate(api_resp)
        assert result.average_rate is None
        assert result.base_currency == "SGD"
        assert result.quote_currency == "USD"
        assert len(result.rates) == 1
        assert result.rates[0].rate == Decimal("0.7432")

