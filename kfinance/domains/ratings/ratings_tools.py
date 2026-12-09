import json
from textwrap import dedent
from typing import Any, Callable, Type

import httpx2
from pydantic import BaseModel, Field, field_validator, model_serializer

from kfinance.client.permission_models import Permission
from kfinance.domains.companies.company_models import prefix_company_id
from kfinance.domains.ratings.id_resolution import resolve_entities
from kfinance.domains.ratings.ratings_models import (
    EntityInfo,
    EntityInfoWithResult,
    IssuerRatings,
    IssuerRatingsResp,
    NameResolution,
    SecurityRatings,
    SecurityRatingsResp,
)
from kfinance.integrations.tool_calling.tool_calling_models import (
    KfinanceTool,
    ToolArgsWithIdentifiers,
    ToolRespWithErrors,
)


class GetIssuerRatingsFromIdentifiersArgs(ToolArgsWithIdentifiers):
    pass


class GetIssuerRatingsFromIdentifiersResp(ToolRespWithErrors):
    """Response for issuer ratings using EntityInfo instead of IdentificationTripleWithCompanyInfo.

    `resolution` (how a name was resolved: not rated, ambiguous, or its alternatives) and `notes`
    are only included when they have content, so other responses look as they did before.
    """

    results: dict[str, EntityInfoWithResult]
    resolution: dict[str, NameResolution] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def serialize_model(self, handler: Callable) -> dict[str, Any]:
        """Leave out empty resolution and notes; errors last and only when there is one."""
        data = handler(self)
        errors = data.pop("errors")
        for field in ("resolution", "notes"):
            if not data[field]:
                data.pop(field)
        if errors:
            data["errors"] = errors
        return data

    @classmethod
    def create(
        cls,
        identifier_results: dict[str, IssuerRatings],
        identifier_info: dict[str, EntityInfo],
        errors: list[str],
        resolution: dict[str, NameResolution] | None = None,
    ) -> "GetIssuerRatingsFromIdentifiersResp":
        """Factory method to create response by combining ratings with entity info."""
        combined_results: dict[str, EntityInfoWithResult] = {}

        for identifier, result in identifier_results.items():
            entity_info = identifier_info[identifier]

            combined_results[identifier] = EntityInfoWithResult(
                data=result,
                entity_name=entity_info.entity_name,
                ticker=entity_info.ticker,
                country=entity_info.country,
            )

        resolution = resolution or {}
        notes = [
            note
            for name_resolution in resolution.values()
            if (note := _shared_name_note(name_resolution))
        ]
        return cls(results=combined_results, resolution=resolution, notes=notes, errors=errors)


def _shared_name_note(name_resolution: NameResolution) -> str | None:
    """When two or more alternatives share a name, tell the LLM to ask which one and use C_ ids."""
    groups: dict[str, list] = {}
    for alternative in name_resolution.alternatives:
        key = " ".join(alternative.company_name.split()).casefold()
        groups.setdefault(key, []).append(alternative)
    shared = next((group for group in groups.values() if len(group) > 1), None)
    if shared is None:
        return None
    example = shared[1]
    place = ", ".join(p for p in (example.city, example.state) if p)
    return (
        f"More than one company is named '{example.company_name}'. Ask the user which one they mean, "
        "then use its C_ id from alternatives as the identifier from now on, e.g. "
        f'identifiers=["{prefix_company_id(example.company_id)}"]'
        + (f" for the one in {place}." if place else ".")
    )


class GetSecurityRatingsFromIdentifiersArgs(BaseModel):
    security_identifiers: list[str] = Field(
        min_length=1,
        description="The security identifiers, which can be a list of ISINs, CUSIPs, CINS, or CIQ security_ids",
    )

    @field_validator("security_identifiers", mode="before")
    @classmethod
    def coerce_security_identifiers(cls, v: Any) -> list[str]:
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


class GetSecurityRatingsFromIdentifiersResp(ToolRespWithErrors):
    """Response for security ratings."""

    results: dict[str, SecurityRatings] = Field(default_factory=dict)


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
        - A company name that matches no rated entity confidently, or several, comes back in `resolution`
          with a status, a message and `alternatives` (C_ ids, usable as identifiers, and `rating_level`).
          `rating_level` "securities_only" means S&P rates only that company's securities, so this tool
          has no ratings for it.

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


async def get_issuer_ratings_from_identifiers(
    identifiers: list[str],
    httpx_client: httpx2.AsyncClient,
) -> GetIssuerRatingsFromIdentifiersResp:
    """Fetch issuer ratings for a list of identifiers."""

    entity_resp = await resolve_entities(identifiers=identifiers, httpx_client=httpx_client)
    errors: list[str] = [
        f"{identifier}: {error}" for identifier, error in entity_resp.errors.items()
    ]

    # check if identifiers were resolved
    if not entity_resp.identifiers_resolved:
        return GetIssuerRatingsFromIdentifiersResp.create(
            identifier_results={},
            identifier_info={},
            errors=errors,
            resolution=entity_resp.resolution,
        )

    entity_ids = [
        entity_info.entity_id for entity_info in entity_resp.identifiers_resolved.values()
    ]

    result = await fetch_issuer_ratings_from_identifiers(
        entity_ids=entity_ids,
        httpx_client=httpx_client,
    )

    # Map results back from entity_id to original identifier
    # Reverse lookup: entity_id -> original identifier and resolved entity info
    entity_id_to_info = {
        entity_info.entity_id: (identifier, entity_info)
        for identifier, entity_info in entity_resp.identifiers_resolved.items()
    }

    identifier_results = {}
    for entity_id_str, ratings_data in result.results.items():
        entity_id = int(entity_id_str)
        original_identifier, _ = entity_id_to_info[entity_id]
        identifier_results[original_identifier] = ratings_data

    # Add errors from API, including what each identifier resolved to
    for entity_id_str, error in result.errors.items():
        entity_id = int(entity_id_str)
        original_identifier, entity_info = entity_id_to_info.get(
            entity_id,
            (entity_id_str, None),
        )

        if entity_info:
            errors.append(
                f"{original_identifier} (resolved to {entity_info.entity_name}, "
                f"entity ID {entity_id}): {error}"
            )
        else:
            errors.append(f"{original_identifier}: {error}")

    return GetIssuerRatingsFromIdentifiersResp.create(
        identifier_results=identifier_results,
        identifier_info=entity_resp.identifiers_resolved,
        errors=errors,
        resolution=entity_resp.resolution,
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
