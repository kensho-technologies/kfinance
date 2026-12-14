import json
from textwrap import dedent
from typing import Any, Awaitable, Callable, Generic, Type, TypeVar

import httpx2
from pydantic import BaseModel, Field, field_validator
from typing_extensions import Self

from kfinance.client.models.response_models import PostResponse
from kfinance.client.permission_models import Permission
from kfinance.domains.ratings.id_resolution import resolve_entities
from kfinance.domains.ratings.ratings_models import (
    EntityIdResp,
    EntityInfo,
    EntityInfoWithResult,
    IssuerRatings,
    IssuerRatingsResp,
    RevenueSources,
    RevenueSourceSecurities,
    RevenueSourceSecuritiesResp,
    RevenueSourcesResp,
    SecurityRatings,
    SecurityRatingsResp,
)
from kfinance.integrations.tool_calling.tool_calling_models import (
    DEFAULT_MAX_IDENTIFIERS,
    KfinanceTool,
    ToolArgsWithIdentifiers,
    ToolRespWithErrors,
)


T = TypeVar("T")


def coerce_to_str_list(v: Any) -> list[str]:
    """Handle bare string or int and stringified JSON list.

    Coerces single values and JSON strings into list[str].
    """
    if isinstance(v, str):
        v = v.strip()
        # Handle stringified JSON lists like '["123", "456"]'
        if v.startswith("[") and v.endswith("]"):
            try:
                parsed = json.loads(v)
                if isinstance(parsed, list):
                    return [str(item) for item in parsed]
            except (json.JSONDecodeError, ValueError):
                pass
        # Bare string like "123456789" -> ["123456789"]
        return [v]
    # Handle bare int like 123456789 -> ["123456789"]
    if isinstance(v, int):
        return [str(v)]
    # Already a list
    return [str(item) for item in v]


# The most securities `/ratings/security_ratings/` accepts in one request.
RATINGS_MAX_SECURITY_IDENTIFIERS = 100

# The most revenue source ids `get_securities_from_revenue_source_ids` accepts in one call. The
# endpoint accepts up to 100, but the tool shares the default limit of the identifier-based ones.
RATINGS_MAX_REVENUE_SOURCE_IDS = DEFAULT_MAX_IDENTIFIERS


class GetIssuerRatingsFromIdentifiersArgs(ToolArgsWithIdentifiers):
    pass


class ToolRespWithEntityInfoAndErrors(ToolRespWithErrors, Generic[T]):
    """A tool response that combines each identifier's result with its resolved EntityInfo.

    The ratings equivalent of ToolRespWithIdInfoAndErrors, which only supports companies.
    """

    results: dict[str, EntityInfoWithResult[T]]

    @classmethod
    def create(
        cls,
        identifier_results: dict[str, T],
        identifier_info: dict[str, EntityInfo],
        errors: list[str],
    ) -> Self:
        """Factory method to create response by combining results with entity info."""
        # Plain dicts, so that each entry is validated once, as the subclass's
        # EntityInfoWithResult[<result type>] rather than as an unbound EntityInfoWithResult[T].
        combined_results: dict[str, dict[str, Any]] = {}

        for identifier, result in identifier_results.items():
            entity_info = identifier_info[identifier]

            combined_results[identifier] = {
                "data": result,
                "entity_name": entity_info.entity_name,
                "ticker": entity_info.ticker,
                "country": entity_info.country,
            }

        return cls.model_validate({"results": combined_results, "errors": errors})


class GetIssuerRatingsFromIdentifiersResp(ToolRespWithEntityInfoAndErrors[IssuerRatings]):
    pass


class GetSecurityRatingsFromIdentifiersArgs(BaseModel):
    security_identifiers: list[str] = Field(
        min_length=1,
        max_length=RATINGS_MAX_SECURITY_IDENTIFIERS,
        description="The security identifiers, which can be a list of ISINs, CUSIPs, CINS, or CIQ security_ids",
    )

    @field_validator("security_identifiers", mode="before")
    @classmethod
    def coerce_security_identifiers(cls, v: Any) -> list[str]:
        """Handle bare string or int and stringified JSON list."""
        return coerce_to_str_list(v)


class GetSecurityRatingsFromIdentifiersResp(ToolRespWithErrors):
    """Response for security ratings."""

    results: dict[str, SecurityRatings] = Field(default_factory=dict)


class GetRevenueSourcesFromIdentifiersArgs(ToolArgsWithIdentifiers):
    pass


class GetRevenueSourcesFromIdentifiersResp(ToolRespWithEntityInfoAndErrors[RevenueSources]):
    pass


class GetSecuritiesFromRevenueSourceIdsArgs(BaseModel):
    revenue_source_ids: list[int] = Field(
        min_length=1,
        max_length=RATINGS_MAX_REVENUE_SOURCE_IDS,
        description="The revenue source ids, as returned by get_revenue_sources_from_identifiers",
    )

    @field_validator("revenue_source_ids", mode="before")
    @classmethod
    def coerce_revenue_source_ids(cls, v: Any) -> list[str]:
        """Handle bare string or int and stringified JSON list.

        Pydantic then validates the strings as the field's ints.
        """
        return coerce_to_str_list(v)


class GetSecuritiesFromRevenueSourceIdsResp(ToolRespWithErrors):
    """Response for revenue source securities."""

    results: dict[str, RevenueSourceSecurities] = Field(default_factory=dict)


class GetIssuerRatingsFromIdentifiers(KfinanceTool):
    name: str = "get_issuer_ratings_from_identifiers"
    description: str = dedent("""
        Get issuer-level credit ratings for one or more entities (companies and sovereigns).

        Returns ratings from credit rating agencies organized by organization type (e.g., ICR) and rating type
        (e.g., FCLONG for foreign currency long-term, STDSHORT for short-term). Each rating includes the current
        rating, rating action, credit watch status, outlook, and historical ratings.

        - Supports multiple identifiers in a single call (tickers, company IDs, company names, ISO alpha-3 codes, ISINs, CUSIPs).
        - For country input, default to ISO alpha-3 codes.
        - Works with both corporate entities (e.g., "AAPL", "Microsoft") and sovereign entities (e.g., "USA", "DEU").
        - Returns the latest rating along with full rating history for each entity.
        - Includes outlook (Stable, Positive, Negative) and credit watch information when available.

        Examples:
        Query: "What are the credit ratings for Apple?"
        Function: get_issuer_ratings_from_identifiers(identifiers=["Apple"])

        Query: "Get issuer ratings for Microsoft and Amazon"
        Function: get_issuer_ratings_from_identifiers(identifiers=["Microsoft", "Amazon"])

        Query: "What is the sovereign credit rating for the United States?"
        Function: get_issuer_ratings_from_identifiers(identifiers=["USA"])

        Query: "Compare ratings for JPMorgan Chase and Bank of America"
        Function: get_issuer_ratings_from_identifiers(identifiers=["JPMorgan Chase", "Bank of America"])
    """).strip()
    args_schema: Type[BaseModel] = GetIssuerRatingsFromIdentifiersArgs
    accepted_permissions: set[Permission] | None = {
        Permission.RatingsPermission,
        Permission.RatingsTrialPermission,
        Permission.GI10YearHistoryPermission,
        Permission.GICurrentPermission,
        Permission.GIFullHistoryPermission,
        Permission.PF10YearHistoryPermission,
        Permission.PFCurrentPermission,
        Permission.PFFullHistoryPermission,
    }

    async def _arun(
        self,
        identifiers: list[str],
    ) -> GetIssuerRatingsFromIdentifiersResp:
        """"""
        return await get_issuer_ratings_from_identifiers(
            identifiers=identifiers,
            httpx_client=self.kfinance_client.httpx_client,
        )


class GetSecurityRatingsFromIdentifiers(KfinanceTool):
    name: str = "get_security_ratings_from_identifiers"
    description: str = dedent("""
        Get credit ratings for one or more securities.

        Returns ratings from credit rating agencies organized by security identifier and rating type
        (e.g., FCLONG for foreign currency long-term, STDSHORT for short-term).

        - Supports multiple security identifiers in a single call (CIQ security IDs, ISINs, CUSIPs, CINSs).
        - Returns the latest rating along with full rating history for each security.
        - Includes outlook (Stable, Positive, Negative) and credit watch information when available.

        Examples:
        Query: "What are the credit ratings for security XXX?"
        Function: get_security_ratings_from_identifiers(security_identifiers=["XXX"])

        Query: "Get ratings for securities 1230 and XXX."
        Function: get_security_ratings_from_identifiers(security_identifiers=["1230", "XXX"])
    """).strip()
    args_schema: Type[BaseModel] = GetSecurityRatingsFromIdentifiersArgs
    accepted_permissions: set[Permission] | None = {
        Permission.RatingsPermission,
        Permission.RatingsTrialPermission,
        Permission.GI10YearHistoryPermission,
        Permission.GICurrentPermission,
        Permission.GIFullHistoryPermission,
        Permission.PF10YearHistoryPermission,
        Permission.PFCurrentPermission,
        Permission.PFFullHistoryPermission,
        Permission.SF10YearHistoryPermission,
        Permission.SFCurrentPermission,
        Permission.SFFullHistoryPermission,
    }

    async def _arun(
        self,
        security_identifiers: list[str],
    ) -> GetSecurityRatingsFromIdentifiersResp:
        """"""
        return await get_security_ratings_from_identifiers(
            security_ids=security_identifiers,
            httpx_client=self.kfinance_client.httpx_client,
        )


class GetRevenueSourcesFromIdentifiers(KfinanceTool):
    name: str = "get_revenue_sources_from_identifiers"
    description: str = dedent("""
        Get the revenue sources for one or more entities.

        A revenue source is a stream of revenue (e.g., a water system, a sales tax, a toll road) that backs
        an entity's debt. Each revenue source is returned with its revenue_source_id and name.

        - Supports multiple identifiers in a single call (tickers, entity IDs, entity names, ISO alpha-3 codes, ISINs, CUSIPs).
        - Use the returned revenue_source_ids with get_securities_from_revenue_source_ids to find the
          securities backed by each revenue source.

        Examples:
        Query: "What are the revenue sources for the City of New York?"
        Function: get_revenue_sources_from_identifiers(identifiers=["City of New York"])

        Query: "List the revenue sources for Chicago and Los Angeles"
        Function: get_revenue_sources_from_identifiers(identifiers=["Chicago", "Los Angeles"])
    """).strip()
    args_schema: Type[BaseModel] = GetRevenueSourcesFromIdentifiersArgs
    accepted_permissions: set[Permission] | None = {
        Permission.RatingsPermission,
        Permission.RatingsTrialPermission,
        Permission.PF10YearHistoryPermission,
        Permission.PFCurrentPermission,
        Permission.PFFullHistoryPermission,
    }

    async def _arun(
        self,
        identifiers: list[str],
    ) -> GetRevenueSourcesFromIdentifiersResp:
        """"""
        return await get_revenue_sources_from_identifiers(
            identifiers=identifiers,
            httpx_client=self.kfinance_client.httpx_client,
        )


class GetSecuritiesFromRevenueSourceIds(KfinanceTool):
    name: str = "get_securities_from_revenue_source_ids"
    description: str = dedent("""
        Get the CIQ security ids of the securities backed by one or more revenue sources.

        - Only accepts revenue_source_ids. Use get_revenue_sources_from_identifiers first to look up
          the revenue_source_ids for an entity.
        - The returned security ids can be passed to get_security_ratings_from_identifiers to get
          the ratings of each security.

        Examples:
        Query: "What securities are backed by revenue source 12345?"
        Function: get_securities_from_revenue_source_ids(revenue_source_ids=[12345])

        Query: "Get the securities for revenue sources 12345 and 67890."
        Function: get_securities_from_revenue_source_ids(revenue_source_ids=[12345, 67890])
    """).strip()
    args_schema: Type[BaseModel] = GetSecuritiesFromRevenueSourceIdsArgs
    accepted_permissions: set[Permission] | None = {
        Permission.RatingsPermission,
        Permission.RatingsTrialPermission,
        Permission.PF10YearHistoryPermission,
        Permission.PFCurrentPermission,
        Permission.PFFullHistoryPermission,
    }

    async def _arun(
        self,
        revenue_source_ids: list[int],
    ) -> GetSecuritiesFromRevenueSourceIdsResp:
        """"""
        return await get_securities_from_revenue_source_ids(
            revenue_source_ids=revenue_source_ids,
            httpx_client=self.kfinance_client.httpx_client,
        )


RespT = TypeVar("RespT", bound=ToolRespWithEntityInfoAndErrors)


def map_entity_id_results_to_identifiers(
    entity_resp: EntityIdResp,
    results: dict[str, T],
    api_errors: dict[str, str],
    errors: list[str],
) -> dict[str, T]:
    """Map results keyed by entity_id back to the original identifiers.

    Identifiers that resolved to the same entity each get that entity's result (or error).
    Results for entities that weren't requested are dropped. API errors are appended to
    `errors`, including what each identifier resolved to.
    """
    # Reverse lookup: entity_id -> original identifiers and their resolved entity info
    entity_id_to_infos: dict[int, list[tuple[str, EntityInfo]]] = {}
    for identifier, entity_info in entity_resp.identifiers_resolved.items():
        entity_id_to_infos.setdefault(entity_info.entity_id, []).append((identifier, entity_info))

    identifier_results = {}
    for entity_id_str, data in results.items():
        for original_identifier, _ in entity_id_to_infos.get(int(entity_id_str), []):
            identifier_results[original_identifier] = data

    for entity_id_str, error in api_errors.items():
        entity_id = int(entity_id_str)
        entity_infos = entity_id_to_infos.get(entity_id)
        if not entity_infos:
            errors.append(f"{entity_id_str}: {error}")
            continue

        for original_identifier, entity_info in entity_infos:
            errors.append(
                f"{original_identifier} (resolved to {entity_info.entity_name}, "
                f"entity ID {entity_id}): {error}"
            )

    return identifier_results


async def get_entity_results_from_identifiers(
    identifiers: list[str],
    httpx_client: httpx2.AsyncClient,
    fetch_results: Callable[[list[int], httpx2.AsyncClient], Awaitable[PostResponse]],
    resp_cls: Type[RespT],
) -> RespT:
    """Resolve identifiers to entities, fetch each entity's results, and map them back.

    `fetch_results` fetches the results for a list of entity ids, keyed by entity id.
    """

    entity_resp = await resolve_entities(identifiers=identifiers, httpx_client=httpx_client)
    errors: list[str] = [
        f"{identifier}: {error}" for identifier, error in entity_resp.errors.items()
    ]

    # check if identifiers were resolved
    if not entity_resp.identifiers_resolved:
        return resp_cls.create(
            identifier_results={},
            identifier_info={},
            errors=errors,
        )

    # Several identifiers can resolve to the same entity, so fetch each entity once.
    entity_ids = list(
        dict.fromkeys(
            entity_info.entity_id for entity_info in entity_resp.identifiers_resolved.values()
        )
    )

    result = await fetch_results(entity_ids, httpx_client)

    identifier_results = map_entity_id_results_to_identifiers(
        entity_resp=entity_resp,
        results=result.results,
        api_errors=result.errors,
        errors=errors,
    )

    return resp_cls.create(
        identifier_results=identifier_results,
        identifier_info=entity_resp.identifiers_resolved,
        errors=errors,
    )


async def get_issuer_ratings_from_identifiers(
    identifiers: list[str],
    httpx_client: httpx2.AsyncClient,
) -> GetIssuerRatingsFromIdentifiersResp:
    """Fetch issuer ratings for a list of identifiers."""
    return await get_entity_results_from_identifiers(
        identifiers=identifiers,
        httpx_client=httpx_client,
        fetch_results=fetch_issuer_ratings_from_identifiers,
        resp_cls=GetIssuerRatingsFromIdentifiersResp,
    )


async def get_security_ratings_from_identifiers(
    security_ids: list[str],
    httpx_client: httpx2.AsyncClient,
) -> GetSecurityRatingsFromIdentifiersResp:
    """Fetch security ratings for a list of identifiers."""

    result = await fetch_security_ratings_from_identifiers(
        security_ids=security_ids,
        httpx_client=httpx_client,
    )

    # Results are already mapped from original identifier to ciq security id.
    errors = [f"{identifier}: {error}" for identifier, error in result.errors.items()]
    return GetSecurityRatingsFromIdentifiersResp(
        results=result.results,
        errors=errors,
    )


async def get_revenue_sources_from_identifiers(
    identifiers: list[str],
    httpx_client: httpx2.AsyncClient,
) -> GetRevenueSourcesFromIdentifiersResp:
    """Fetch revenue sources for a list of identifiers."""
    return await get_entity_results_from_identifiers(
        identifiers=identifiers,
        httpx_client=httpx_client,
        fetch_results=fetch_revenue_sources_from_identifiers,
        resp_cls=GetRevenueSourcesFromIdentifiersResp,
    )


async def get_securities_from_revenue_source_ids(
    revenue_source_ids: list[int],
    httpx_client: httpx2.AsyncClient,
) -> GetSecuritiesFromRevenueSourceIdsResp:
    """Fetch the securities for a list of revenue source ids."""

    result = await fetch_securities_from_revenue_source_ids(
        revenue_source_ids=revenue_source_ids,
        httpx_client=httpx_client,
    )

    errors = [f"{revenue_source_id}: {error}" for revenue_source_id, error in result.errors.items()]
    return GetSecuritiesFromRevenueSourceIdsResp(
        results=result.results,
        errors=errors,
    )


async def fetch_issuer_ratings_from_identifiers(
    entity_ids: list[int],
    httpx_client: httpx2.AsyncClient,
) -> IssuerRatingsResp:
    """Fetch issuer-level ratings for one or more entities."""
    url = "/ratings/issuer_ratings/"
    payload: dict[str, str | list[int]] = {"entity_ids": entity_ids}

    resp = await httpx_client.post(url=url, json=payload)
    resp.raise_for_status()
    return IssuerRatingsResp.model_validate(resp.json())


async def fetch_security_ratings_from_identifiers(
    security_ids: list[str],
    httpx_client: httpx2.AsyncClient,
) -> SecurityRatingsResp:
    """Fetch security-level ratings for one or more securities."""
    url = "/ratings/security_ratings/"
    payload: dict[str, str | list[str]] = {"security_ids": security_ids}

    resp = await httpx_client.post(url=url, json=payload)
    resp.raise_for_status()
    return SecurityRatingsResp.model_validate(resp.json())


async def fetch_revenue_sources_from_identifiers(
    entity_ids: list[int],
    httpx_client: httpx2.AsyncClient,
) -> RevenueSourcesResp:
    """Fetch revenue sources for one or more entities."""
    url = "/ratings/revenue_sources/"
    payload: dict[str, list[int]] = {"entity_ids": entity_ids}

    resp = await httpx_client.post(url=url, json=payload)
    resp.raise_for_status()
    return RevenueSourcesResp.model_validate(resp.json())


async def fetch_securities_from_revenue_source_ids(
    revenue_source_ids: list[int],
    httpx_client: httpx2.AsyncClient,
) -> RevenueSourceSecuritiesResp:
    """Fetch the CIQ security ids for one or more revenue sources."""
    url = "/ratings/revenue_source_securities/"
    payload: dict[str, list[int]] = {"revenue_source_ids": revenue_source_ids}

    resp = await httpx_client.post(url=url, json=payload)
    resp.raise_for_status()
    return RevenueSourceSecuritiesResp.model_validate(resp.json())
