from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class ExchangeRatePoint(BaseModel):
    """Single exchange rate on a given date."""

    date: date
    rate: Decimal


class ExchangeRateResponse(BaseModel):
    """Response model for the exchange_rate endpoint.

    In a currency pair like EUR/USD, the base currency (EUR) is the first
    currency listed and always equals 1 unit, while the quote currency (USD)
    is the second currency and shows how much of it you need to buy one unit
    of the base currency.
    """

    base_currency: str
    quote_currency: str
    start_date: date | None = None
    end_date: date | None = None
    rates: list[ExchangeRatePoint]
    average_rate: Decimal | None = None
    errors: list[str] = Field(default_factory=list)
