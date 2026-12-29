from datetime import date
from textwrap import dedent
from typing import Type

import httpx2
from pydantic import BaseModel, Field

from kfinance.client.permission_models import Permission
from kfinance.domains.fx_rates.fx_rates_models import ExchangeRateResponse
from kfinance.integrations.tool_calling.tool_calling_models import KfinanceTool


class GetFxRatesArgs(BaseModel):
    base_currency: str = Field(
        description=(
            "ISO 4217 currency code for the base currency (e.g. EUR, GBP, SGD). "
            "The base currency is the first currency in a pair and always equals 1 unit."
        ),
    )
    quote_currency: str = Field(
        description=(
            "ISO 4217 currency code for the quote currency (e.g. USD, EUR, JPY). "
            "The quote currency is the second currency in a pair and shows how much "
            "of it you need to buy one unit of the base currency. Defaults to USD."
        ),
        default="USD",
    )
    start_date: date | None = Field(
        description="Start of date range (YYYY-MM-DD). Omit for the latest available rate.",
        default=None,
    )
    end_date: date | None = Field(
        description="End of date range (YYYY-MM-DD). Omit for the latest available rate.",
        default=None,
    )
    average: bool = Field(
        description="When true, include the average rate over the date range.",
        default=False,
    )


class GetFxRates(KfinanceTool):
    name: str = "get_fx_rates"
    description: str = dedent("""
        Get foreign exchange rates for a currency pair over a date range.

        In a currency pair like EUR/USD, the base currency (EUR) is the first currency
        listed and always equals 1 unit, while the quote currency (USD) is the second
        currency and shows how much of it you need to buy one unit of the base currency.

        - base_currency and quote_currency must be valid ISO 4217 currency codes.
        - When start_date and end_date are omitted, returns the latest available rate for both the base and quote currencies.
        - When average is true, only the average rate over the period is returned (individual daily rates are omitted).
        - The response's start_date and end_date reflect the actual dates of the data
          returned, not the requested range.

        Examples:
        Query: "What is the exchange rate from EUR to USD?"
        Function: get_fx_rates(base_currency="EUR", quote_currency="USD")

        Query: "What was the SGD/USD rate on November 23, 2026?"
        Function: get_fx_rates(base_currency="SGD", quote_currency="USD", start_date="2026-11-23", end_date="2026-11-23")

        Query: "What was the average GBP/EUR rate in December 2026?"
        Function: get_fx_rates(base_currency="GBP", quote_currency="EUR", start_date="2026-12-01", end_date="2026-12-31", average=true)
    """).strip()
    args_schema: Type[BaseModel] = GetFxRatesArgs
    accepted_permissions: set[Permission] | None = None

    async def _arun(
        self,
        base_currency: str,
        quote_currency: str = "USD",
        start_date: date | None = None,
        end_date: date | None = None,
        average: bool = False,
    ) -> ExchangeRateResponse:
        """"""
        return await get_fx_rates(
            base_currency=base_currency,
            quote_currency=quote_currency,
            start_date=start_date,
            end_date=end_date,
            average=average,
            httpx_client=self.kfinance_client.httpx_client,
        )


async def get_fx_rates(
    base_currency: str,
    quote_currency: str,
    httpx_client: httpx2.AsyncClient,
    start_date: date | None = None,
    end_date: date | None = None,
    average: bool = False,
) -> ExchangeRateResponse:
    """Fetch exchange rates for a currency pair."""
    params: dict[str, str] = {
        "base_currency": base_currency,
        "quote_currency": quote_currency,
    }
    if start_date is not None:
        params["start_date"] = start_date.isoformat()
    if end_date is not None:
        params["end_date"] = end_date.isoformat()
    if average:
        params["average"] = "true"

    resp = await httpx_client.get(url="/exchange_rate/", params=params)
    resp.raise_for_status()
    result = ExchangeRateResponse.model_validate(resp.json())
    if average:
        result.rates = []
    return result
