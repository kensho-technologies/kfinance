from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from kfinance.domains.companies.company_models import CompanyIdAndName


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


# How S&P rates a company. issuer: the company itself is rated, so the issuer ratings tool has its
# ratings (its securities may be rated too); securities_only: only its securities are rated, so the
# issuer ratings tool has none; none: no S&P rating.
RatingLevel = Literal["issuer", "securities_only", "none"]
IdentifierStatus = Literal[
    "answer", "no_confident_rated_match", "no_rated_match", "multiple_rated_matches"
]


class RatingsAlternative(CompanyIdAndName):
    """A company a ratings name could mean, from LFA's ratings or companies index.

    company_id serializes as C_<id>, which the ratings tools accept as an identifier.
    """

    rating_level: RatingLevel
    city: str | None = None
    state: str | None = None
    # ISO alpha-3
    country: str | None = None
    parent: str | None = None


class NameResolution(BaseModel):
    """How the server resolved a ratings name through its "not rated" decision."""

    identifier_status: IdentifierStatus
    message: str | None = None
    alternatives: list[RatingsAlternative] = Field(default_factory=list)


class EntityIdResp(BaseModel):
    """A response from the resolve_entities endpoint (POST /ratings/resolve_entities).

    For easier handling within tools, we split the api response into
    identifiers_resolved (successful resolution) and errors (resolution failed).
    resolution (empty from servers without the "not rated" decision) says how a name was
    resolved when that adds to the result: not rated, ambiguous, or the alternatives.
    """

    identifiers_resolved: dict[str, EntityInfo] = Field(
        description="A mapping of all identifiers that could successfully be resolved"
        "to the corresponding identification triples."
    )
    errors: dict[str, str] = Field(
        description="A mapping of all identifiers that could not be resolved."
    )
    resolution: dict[str, NameResolution] = Field(default_factory=dict)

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
            output: dict[str, dict] = dict(
                identifiers_resolved=dict(), errors=dict(), resolution=data.get("resolution") or {}
            )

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


class EntityInfoWithResult(BaseModel):
    """Entity information combined with issuer ratings data.

    Uses entity_name instead of company_name since entities can represent
    non-company entities (countries, sovereigns, etc.).
    """

    entity_name: str | None
    ticker: str | None
    country: str | None
    data: "IssuerRatings"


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
    """Data for a single rating type (e.g., FCLONG, STDSHORT).

    If no rating is marked as latest, all ratings will be in history and latest will be None.
    """

    source: str
    latest: RatingDetail
    history: list[RatingDetail] = Field(default_factory=list)


class IssuerRatingTypeData(RatingTypeData):
    """Issuer level data for a single rating type (e.g., FCLONG, STDSHORT)."""

    last_review_date: datetime | None = Field(default=None)


class IssuerRatings(BaseModel):
    """Response structure for a single entity's issuer-level ratings.

    Nested dict structure: org_debt_type_code -> rating_type_code -> RatingTypeData
    """

    ratings: dict[str, dict[str, IssuerRatingTypeData]] = Field(default_factory=dict)


class IssuerRatingsResp(BaseModel):
    """Response structure for issuer-level ratings."""

    results: dict[str, IssuerRatings] = Field(default_factory=dict)
    errors: dict[str, str] = Field(default_factory=dict)


class SecurityRatings(BaseModel):
    """Response structure for a single security's ratings.

    Nested dict structure: rating_type_code -> RatingTypeData
    """

    ciq_security_id: int | None = None
    ratings: dict[str, RatingTypeData] = Field(default_factory=dict)


class SecurityRatingsResp(BaseModel):
    """Response structure for security-level ratings."""

    results: dict[str, SecurityRatings] = Field(default_factory=dict)
    errors: dict[str, str] = Field(default_factory=dict)
