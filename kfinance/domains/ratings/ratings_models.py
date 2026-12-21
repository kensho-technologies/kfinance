from datetime import datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field, model_validator

from kfinance.client.models.response_models import PostResponse


T = TypeVar("T")


class EntityInfo(BaseModel):
    """Resolved entity information for a single identifier.

    An entity represents any rateable entity in the ratings system, including sovereigns.
    The user will provide an identifier (e.g., "AAPL", "USA", "Microsoft")
    which gets resolved to an entity_id.

    Note that for companies: entity_id == company_id and
    for sovereigns/countries: entity_id is a unique ID for that country.
    """

    entity_id: int
    entity_name: str | None
    ticker: str | None
    country: str | None


class EntityIdResp(BaseModel):
    """A response from the resolve_entities endpoint (POST /ratings/resolve_entities).

    For easier handling within tools, we split the api response into
    identifiers_resolved (successful resolution) and errors (resolution failed).
    """

    identifiers_resolved: dict[str, EntityInfo] = Field(
        description="A mapping of all identifiers that could successfully be resolved"
        "to the corresponding identification triples."
    )
    errors: dict[str, str] = Field(
        description="A mapping of all identifiers that could not be resolved."
    )

    @model_validator(mode="before")
    @classmethod
    def separate_successful_and_failed_resolutions(cls, data: Any) -> Any:
        """Split response into identifiers_resolved (success) and errors

        Pre-processed API response:
        {
            'data': {
                'USA': {'entity_id': 12425677, 'entity_name': 'United States', 'ticker': null, 'country': 'USA'},
                'non-existent-company': {'error': 'No identification triple found for the provided identifier: NON-EXISTENT-COMPANY of type: ticker'}
            }
        }

        Post-processed API response:
        {
            'identifiers_resolved': {
                'USA': {'entity_id': 12425677, 'entity_name': 'United States', 'ticker': null, 'country': 'USA'},
            },
            'errors': {
                'non-existent-company': 'No identification triple found for the provided identifier: NON-EXISTENT-COMPANY of type: ticker'
            }
        }


        """
        # Separate successful and failed resolutions for kfinance api responses
        if isinstance(data, dict) and "data" in data:
            output: dict[str, dict] = dict(identifiers_resolved=dict(), errors=dict())

            for key, val in data["data"].items():
                if "error" in val:
                    output["errors"][key] = val["error"]
                else:
                    output["identifiers_resolved"][key] = val
            return output
        # In all other cases (e.g. EntityIdResp directly initialized),
        # just return the data.
        else:
            return data


class EntityInfoWithResult(BaseModel, Generic[T]):
    """Entity information combined with the result for that entity.

    Uses entity_name instead of company_name since entities can represent
    non-company entities (countries, sovereigns, etc.).
    """

    entity_name: str | None
    ticker: str | None
    country: str | None
    data: T


class RatingDetail(BaseModel):
    """Single rating detail (reusable for latest and history)."""

    rating: str | None = Field(default=None)
    rating_datetime: datetime
    rating_action_word: str | None = Field(default=None)
    credit_watch: str | None = Field(default=None)
    credit_watch_datetime: datetime | None = Field(default=None)
    outlook: str | None = Field(default=None)
    outlook_datetime: datetime | None = Field(default=None)


class RatingTypeData(BaseModel):
    """Data for a single rating type.

    Rating types are full names, e.g. "Foreign Currency Long Term" or "Local Currency Short Term".

    If no rating is marked as latest, all ratings will be in history and latest will be None.
    """

    source: str
    latest: RatingDetail | None = Field(default=None)
    history: list[RatingDetail] = Field(default_factory=list)


class IssuerRatingTypeData(RatingTypeData):
    """Issuer level data for a single rating type (e.g., "Foreign Currency Long Term")."""

    last_review_date: datetime | None = Field(default=None)


class IssuerRatings(BaseModel):
    """Response structure for a single entity's issuer-level ratings.

    Nested dict structure: org_debt_type_code -> rating_type_code -> RatingTypeData
    """

    ratings: dict[str, dict[str, IssuerRatingTypeData]] = Field(default_factory=dict)


class IssuerRatingsResp(PostResponse[IssuerRatings]):
    """Response structure for issuer-level ratings."""

    # The API leaves out results when every requested entity errors.
    results: dict[str, IssuerRatings] = Field(default_factory=dict)


class SecurityRatings(BaseModel):
    """Response structure for a single security's ratings.

    Nested dict structure: rating_type_code -> RatingTypeData
    """

    ciq_security_id: int | None = None
    ratings: dict[str, RatingTypeData] = Field(default_factory=dict)


class SecurityRatingsResp(PostResponse[SecurityRatings]):
    """Response structure for security-level ratings."""

    # Default to no results, so that a response with only errors still validates.
    results: dict[str, SecurityRatings] = Field(default_factory=dict)


class RevenueSource(BaseModel):
    """A single revenue source belonging to an entity."""

    revenue_source_id: int
    revenue_source_name: str


class RevenueSources(BaseModel):
    """Response structure for a single entity's revenue sources."""

    revenue_sources: list[RevenueSource] = Field(default_factory=list)


class RevenueSourcesResp(PostResponse[RevenueSources]):
    """Response structure for revenue sources, keyed by entity id."""

    # The API leaves out results when every requested entity errors.
    results: dict[str, RevenueSources] = Field(default_factory=dict)


class RevenueSourceSecurities(BaseModel):
    """Response structure for the CIQ security ids under a single revenue source."""

    securities: list[int] = Field(default_factory=list)


class RevenueSourceSecuritiesWithRatingsSummary(BaseModel):
    """A single revenue source's CIQ security ids, with a count of their latest ratings.

    Nested dict structure: rating_type_code -> rating -> number of securities. Each rating type
    only counts the securities that have ratings of that type, and one without a latest rating of
    the type counts as "NR" under it. Only the securities_in_summary securities that ratings data
    came back for are counted, out of the revenue source's security_count securities.
    """

    security_count: int = 0
    securities_in_summary: int = 0
    ratings_summary: dict[str, dict[str, int]] = Field(default_factory=dict)
    securities: list[int] = Field(default_factory=list)


class RevenueSourceSecuritiesResp(PostResponse[RevenueSourceSecurities]):
    """Response structure for revenue source securities, keyed by revenue source id."""

    # Default to no results, so that a response with only errors still validates.
    results: dict[str, RevenueSourceSecurities] = Field(default_factory=dict)
