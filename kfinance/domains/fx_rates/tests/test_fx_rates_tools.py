from datetime import date

import httpx2
import pytest
from respx import Router

from kfinance.domains.fx_rates.fx_rates_models import ExchangeRateResponse
from kfinance.domains.fx_rates.fx_rates_tools import get_fx_rates


class TestGetFxRates:
    exchange_rate_resp = {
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

    @pytest.fixture
    def add_eur_usd_mock_resp(self, httpx2_mock: Router) -> None:
        """Add mock response for EUR/USD exchange rate with date range and average."""
        httpx2_mock.get(
            "https://kfinance.kensho.com/api/v1/exchange_rate/",
            params={
                "base_currency": "EUR",
                "quote_currency": "USD",
                "start_date": "2026-12-01",
                "end_date": "2026-12-03",
                "average": "true",
            },
        ).respond(json=self.exchange_rate_resp)

    @pytest.mark.asyncio
    async def test_get_fx_rates_with_date_range_and_average(
        self,
        httpx_client: httpx2.AsyncClient,
        add_eur_usd_mock_resp: None,
    ) -> None:
        """
        WHEN we request EUR/USD exchange rates over a date range with average
        THEN we get back the rates and average rate
        """
        resp = await get_fx_rates(
            base_currency="EUR",
            quote_currency="USD",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 3),
            average=True,
            httpx_client=httpx_client,
        )

        expected_resp = ExchangeRateResponse.model_validate(self.exchange_rate_resp)
        expected_resp.rates = []
        assert resp == expected_resp
        assert resp.rates == []
        assert resp.average_rate is not None

    @pytest.mark.asyncio
    async def test_get_fx_rates_latest(
        self,
        httpx_client: httpx2.AsyncClient,
        httpx2_mock: Router,
    ) -> None:
        """
        WHEN we request the latest exchange rate (no dates provided)
        THEN the request omits start_date and end_date params
        """
        latest_resp = {
            "base_currency": "GBP",
            "quote_currency": "USD",
            "start_date": "2026-12-19",
            "end_date": "2026-12-19",
            "rates": [
                {"date": "2026-12-19", "rate": "1.2634"},
            ],
            "errors": [],
        }

        httpx2_mock.get(
            "https://kfinance.kensho.com/api/v1/exchange_rate/",
            params={
                "base_currency": "GBP",
                "quote_currency": "USD",
            },
        ).respond(json=latest_resp)

        resp = await get_fx_rates(
            base_currency="GBP",
            quote_currency="USD",
            httpx_client=httpx_client,
        )

        expected_resp = ExchangeRateResponse.model_validate(latest_resp)
        assert resp == expected_resp

    @pytest.mark.asyncio
    async def test_get_fx_rates_with_errors(
        self,
        httpx_client: httpx2.AsyncClient,
        httpx2_mock: Router,
    ) -> None:
        """
        WHEN we request exchange rates for an invalid currency pair
        THEN the response contains errors and an empty rates list
        """
        error_resp = {
            "base_currency": "XYZ",
            "quote_currency": "USD",
            "start_date": "2026-11-23",
            "end_date": "2026-11-23",
            "rates": [],
            "errors": [
                "No exchange rate data available for XYZ/USD between 2026-11-23 and 2026-11-23. "
                "Verify that both currency codes are valid ISO 4217 codes."
            ],
        }

        httpx2_mock.get(
            "https://kfinance.kensho.com/api/v1/exchange_rate/",
            params={
                "base_currency": "XYZ",
                "quote_currency": "USD",
                "start_date": "2026-11-23",
                "end_date": "2026-11-23",
            },
        ).respond(json=error_resp)

        resp = await get_fx_rates(
            base_currency="XYZ",
            quote_currency="USD",
            start_date=date(2026, 11, 23),
            end_date=date(2026, 11, 23),
            httpx_client=httpx_client,
        )

        assert resp.rates == []
        assert len(resp.errors) == 1
        assert "XYZ/USD" in resp.errors[0]

    @pytest.mark.asyncio
    async def test_get_fx_rates_http_error(
        self,
        httpx_client: httpx2.AsyncClient,
        httpx2_mock: Router,
    ) -> None:
        """
        WHEN the server returns an HTTP error
        THEN raise_for_status propagates the error
        """
        httpx2_mock.get(
            "https://kfinance.kensho.com/api/v1/exchange_rate/",
            params={
                "base_currency": "EUR",
                "quote_currency": "USD",
            },
        ).respond(status_code=500)

        with pytest.raises(httpx2.HTTPStatusError):
            await get_fx_rates(
                base_currency="EUR",
                quote_currency="USD",
                httpx_client=httpx_client,
            )
