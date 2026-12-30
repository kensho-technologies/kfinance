from datetime import date
from typing import Annotated

from pydantic import BaseModel, Field
from strenum import StrEnum


NumPeriodsForward = Annotated[
    int,
    Field(
        ge=0,
        le=99,
        description=(
            "The number of future fiscal periods to retrieve estimate data for, counted from the "
            "company's most recently reported period. Future periods are those the company has "
            "not yet reported results for. forward=1 returns the next unreported period, forward=2"
            " adds the period after that, and so on."
        ),
    ),
]

NumPeriodsBackward = Annotated[
    int,
    Field(
        ge=0,
        le=99,
        description=(
            "The number of past fiscal periods to retrieve estimate data for, counted back from "
            "and including the company's most recently reported period. backward=1 returns the "
            "latest reported period, backward=2 adds the period before it, and so on."
        ),
    ),
]

SurprisePeriodsBackward = Annotated[
    int,
    Field(
        ge=1,
        le=12,
        description=(
            "The number of past periods to retrieve surprise data for, counted back from "
            "and including the company's most recently reported period. backward=1 returns the "
            "latest reported period, backward=2 adds the period before it, and so on."
        ),
    ),
]

# Constrained integer types for period counts
NumPeriods = Annotated[
    int,
    Field(ge=1, le=99, description="The number of periods to retrieve data for (1-99)"),
]

NumPeriodsBack = Annotated[
    int,
    Field(
        ge=0,
        le=99,
        description="The end period of the data range expressed as number of periods back relative to the present period (0-99)",
    ),
]


class PeriodType(StrEnum):
    """The period type"""

    annual = "annual"
    quarterly = "quarterly"
    ltm = "ltm"
    ytd = "ytd"


class EstimatePeriodType(StrEnum):
    annual = "annual"
    quarterly = "quarterly"
    semi_annual = "semi_annual"


class EstimateType(StrEnum):
    consensus = "consensus"
    guidance = "guidance"


class Periodicity(StrEnum):
    """The frequency or interval at which the historical data points are sampled or aggregated. Periodicity is not the same as the date range. The date range specifies the time span over which the data is retrieved, while periodicity determines how the data within that date range is aggregated."""

    day = "day"
    week = "week"
    month = "month"
    year = "year"


class EndpointType(StrEnum):
    """The type of API endpoint to use for financial data retrieval"""

    absolute = "absolute"
    relative = "relative"


class YearAndQuarter(BaseModel):
    year: int
    quarter: int


class LatestAnnualPeriod(BaseModel):
    latest_year: int


class LatestQuarterlyPeriod(BaseModel):
    latest_quarter: int
    latest_year: int


class CurrentPeriod(BaseModel):
    current_year: int
    current_quarter: int
    current_month: int
    current_date: date


class LatestPeriods(BaseModel):
    annual: LatestAnnualPeriod
    quarterly: LatestQuarterlyPeriod
    now: CurrentPeriod
