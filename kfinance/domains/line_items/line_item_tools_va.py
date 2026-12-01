from collections import defaultdict
from textwrap import dedent
from typing import Any, Literal, Type, cast

import httpx2
from pydantic import BaseModel, Field

from kfinance.client.id_resolution import unified_fetch_id_triples
from kfinance.client.models.date_and_period_models import EstimatePeriodType
from kfinance.client.models.response_models import PostResponseWithLineItemMetadata
from kfinance.client.permission_models import Permission
from kfinance.domains.line_items.line_item_models import (
    AlternativeLineItemMetadata,
    CalendarType,
    LineItemResp,
)
from kfinance.domains.line_items.line_item_tools import (
    CAPITAL_IQ_LINE_ITEM_PERMISSIONS,
    SNL_LINE_ITEM_PERMISSIONS,
    VISIBLE_ALPHA_LINE_ITEM_PERMISSIONS,
    BaseFinancialLineItemFromIdentifiersArgs,
    GetFinancialLineItemFromIdentifiersResp,
    PermissionGatedParagraph,
    describe_for_permissions,
)
from kfinance.domains.line_items.response_notes import (
    insert_fiscal_period_notes,
    insert_source_link_note,
)
from kfinance.integrations.tool_calling.tool_calling_models import (
    KfinanceTool,
)


class GetVisibleAlphaFinancialLineItemFromIdentifiersArgs(BaseFinancialLineItemFromIdentifiersArgs):
    line_item_search: str = Field(
        description="The financial metric, business measure, or quantitative data point to retrieve. Use descriptive natural language. Preserve the specificity of what the user asked for; keep any product, model, series, segment, or region qualifiers they named rather than generalizing to a broader metric. When the user names several distinct items, make a separate call per item using its specific name."
    )
    period_type: EstimatePeriodType | None = Field(
        default=None, description="The period type (annual, quarterly, or semi_annual)"
    )
    currency: str | None = Field(
        default=None,
        description="ISO 4217 currency code to return values in (e.g. 'USD', 'EUR'). Defaults to the reporting currency if not specified.",
    )


_VA_DESCRIPTION_INTRO = (
    "Get any reported financial metric for a list of identifiers: including company-level,"
    " segment-level, product-level, and geographic metrics, as well as ratios and per-unit"
    " figures. This is the primary tool for a specific named metric. The freeform"
    " `line_item_search` query is matched semantically against a large catalog, so phrase it"
    " descriptively and prefer this tool before segment- or statement-specific tools."
    " Returns Visible Alpha data."
)
_VA_DESCRIPTION_REFERRALS: list[PermissionGatedParagraph] = [
    PermissionGatedParagraph(
        permissions=CAPITAL_IQ_LINE_ITEM_PERMISSIONS,
        text=(
            "Prefer this over `get_financial_line_item_from_identifiers` (Capital IQ) unless the user"
            " asks for Capital IQ data or the requested data is not available in Visible Alpha."
        ),
    ),
    PermissionGatedParagraph(
        permissions=SNL_LINE_ITEM_PERMISSIONS,
        text=(
            "For banks, bank holding companies, savings institutions, and credit unions, use"
            " `get_snl_bankreg_financial_line_item_from_identifiers` (SNL bank regulatory data)"
            " instead, unless the user asks for Visible Alpha data or company-reported figures, or"
            " that tool has no matching data."
        ),
    ),
]
_VA_DESCRIPTION_BODY = dedent("""
        - Returns reported (actual, historical) figures. For forward-looking forecasts or consensus expectations, use `get_visible_alpha_consensus_estimates_from_identifiers` instead.
        - For a ratio, percentage, or proportion, prefer a pre-computed ratio metric from the results or `top_ranked_alternatives`, if available, over fetching a single raw component.
        - When possible, pass multiple identifiers in a single call rather than making multiple calls.
        - To fetch the most recent value, leave all time parameters as null.
        - To filter by time, use either absolute time (start_year, end_year, start_quarter, end_quarter) OR relative time (num_periods, num_periods_back)—but not both.
        - Set calendar_type based on how the query references the time period—use "fiscal" for fiscal year references and "calendar" for calendar year references.
        - When calendar_type=None, it defaults to 'fiscal'.
        - Exception: with multiple identifiers and absolute time, calendar_type=None defaults to 'calendar' for cross-company comparability; calendar_type='fiscal' returns fiscal data but should not be compared across companies since fiscal years have different end dates.

        Examples:
        Query: "Get MSFT and AAPL revenue and gross profit quarterly"
        Function: get_visible_alpha_financial_line_item_from_identifiers(line_item_search="total revenue", identifiers=["MSFT", "AAPL"], period_type="quarterly")
        Function: get_visible_alpha_financial_line_item_from_identifiers(line_item_search="gross profit", identifiers=["MSFT", "AAPL"], period_type="quarterly")

        Query: "How much money did TSMC make for 5nm wafers"
        Function: get_visible_alpha_financial_line_item_from_identifiers(line_item_search="revenue from 5nm wafers", identifiers=["TSMC"])

        Query: "Tesla automotive gross margin for FY2023"
        Function: get_visible_alpha_financial_line_item_from_identifiers(line_item_search="automotive gross margin", identifiers=["Tesla"], period_type="annual", calendar_type="fiscal", start_year=2023, end_year=2023)

        Query: "Most recent three quarters except one ppe for Exxon and Hasbro"
        Function: get_visible_alpha_financial_line_item_from_identifiers(line_item_search="property plant and equipment", period_type="quarterly", num_periods=2, num_periods_back=1, identifiers=["Exxon", "Hasbro"])

        Query: "Get AAPL revenue in EUR"
        Function: get_visible_alpha_financial_line_item_from_identifiers(line_item_search="revenue", identifiers=["AAPL"], currency="EUR")
""").strip()


class GetVisibleAlphaFinancialLineItemFromIdentifiers(KfinanceTool):
    name: str = "get_visible_alpha_financial_line_item_from_identifiers"
    description: str = describe_for_permissions(
        intro=_VA_DESCRIPTION_INTRO,
        gated_paragraphs=_VA_DESCRIPTION_REFERRALS,
        body=_VA_DESCRIPTION_BODY,
        permissions=set(Permission),
    )
    args_schema: Type[BaseModel] = GetVisibleAlphaFinancialLineItemFromIdentifiersArgs
    accepted_permissions: set[Permission] | None = VISIBLE_ALPHA_LINE_ITEM_PERMISSIONS

    def apply_user_permissions(self, permissions: set[Permission]) -> None:
        """Refer the model only to the line-item tools the user can call."""
        self.description = describe_for_permissions(
            intro=_VA_DESCRIPTION_INTRO,
            gated_paragraphs=_VA_DESCRIPTION_REFERRALS,
            body=_VA_DESCRIPTION_BODY,
            permissions=permissions,
        )

    async def _arun(
        self,
        identifiers: list[str],
        line_item_search: str,
        period_type: EstimatePeriodType | None = None,
        start_year: int | None = None,
        end_year: int | None = None,
        start_quarter: Literal["1", "2", "3", "4"] | None = None,
        end_quarter: Literal["1", "2", "3", "4"] | None = None,
        calendar_type: CalendarType | None = None,
        num_periods: int | None = None,
        num_periods_back: int | None = None,
        currency: str | None = None,
    ) -> GetFinancialLineItemFromIdentifiersResp:
        """"""
        return await get_visible_alpha_financial_line_item_from_identifiers(
            identifiers=identifiers,
            line_item_search=line_item_search,
            httpx_client=self.kfinance_client.httpx_client,
            period_type=period_type,
            start_year=start_year,
            end_year=end_year,
            start_quarter=cast(Literal[1, 2, 3, 4], int(start_quarter)) if start_quarter else None,
            end_quarter=cast(Literal[1, 2, 3, 4], int(end_quarter)) if end_quarter else None,
            calendar_type=calendar_type,
            num_periods=num_periods,
            num_periods_back=num_periods_back,
            currency=currency,
        )


async def fetch_visible_alpha_line_item_from_company_ids(
    company_ids: list[int],
    line_item_search: str,
    httpx_client: httpx2.AsyncClient,
    period_type: EstimatePeriodType | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
    start_quarter: Literal[1, 2, 3, 4] | None = None,
    end_quarter: Literal[1, 2, 3, 4] | None = None,
    calendar_type: CalendarType | None = None,
    num_periods: int | None = None,
    num_periods_back: int | None = None,
    currency: str | None = None,
) -> PostResponseWithLineItemMetadata[LineItemResp]:
    """Fetch line items for a list of company IDs using Visible Alpha as the data source."""
    params: dict[str, Any] = {
        "company_ids": company_ids,
        "line_item_search": line_item_search,
    }

    if period_type is not None:
        params["period_type"] = period_type.value
    if start_year is not None:
        params["start_year"] = start_year
    if end_year is not None:
        params["end_year"] = end_year
    if start_quarter is not None:
        params["start_quarter"] = start_quarter
    if end_quarter is not None:
        params["end_quarter"] = end_quarter
    if calendar_type is not None:
        params["calendar_type"] = calendar_type.value
    if num_periods is not None:
        params["num_periods"] = num_periods
    if num_periods_back is not None:
        params["num_periods_back"] = num_periods_back
    if currency is not None:
        params["currency"] = currency

    resp = await httpx_client.post(url="/line_item/visible_alpha", json=params)
    resp.raise_for_status()

    return PostResponseWithLineItemMetadata[LineItemResp].model_validate(resp.json())


async def get_visible_alpha_financial_line_item_from_identifiers(
    identifiers: list[str],
    line_item_search: str,
    httpx_client: httpx2.AsyncClient,
    period_type: EstimatePeriodType | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
    start_quarter: Literal[1, 2, 3, 4] | None = None,
    end_quarter: Literal[1, 2, 3, 4] | None = None,
    calendar_type: CalendarType | None = None,
    num_periods: int | None = None,
    num_periods_back: int | None = None,
    currency: str | None = None,
) -> GetFinancialLineItemFromIdentifiersResp:
    """Fetch financial line items for all identifiers using Visible Alpha as the data source."""

    id_triple_resp = await unified_fetch_id_triples(
        identifiers=identifiers, httpx_client=httpx_client
    )
    errors: dict[str, list[str]] = defaultdict(list)
    for identifier, error in id_triple_resp.errors.items():
        errors[identifier].append(error)

    metadata: dict[str, AlternativeLineItemMetadata] = {}
    if id_triple_resp.company_ids:
        line_item_resp = await fetch_visible_alpha_line_item_from_company_ids(
            company_ids=id_triple_resp.company_ids,
            line_item_search=line_item_search,
            httpx_client=httpx_client,
            period_type=period_type,
            start_year=start_year,
            end_year=end_year,
            start_quarter=start_quarter,
            end_quarter=end_quarter,
            calendar_type=calendar_type,
            num_periods=num_periods,
            num_periods_back=num_periods_back,
            currency=currency,
        )

        for company_id_str, error in line_item_resp.errors.items():
            original_identifier = id_triple_resp.get_identifier_from_company_id(int(company_id_str))
            errors[original_identifier].append(error)

        identifier_to_results = {}
        for company_id_str, line_item_data in line_item_resp.results.items():
            original_identifier = id_triple_resp.get_identifier_from_company_id(int(company_id_str))
            identifier_to_results[original_identifier] = line_item_data

        for company_id_str, meta in line_item_resp.metadata.items():
            original_identifier = id_triple_resp.get_identifier_from_company_id(int(company_id_str))
            metadata[original_identifier] = meta

        results = identifier_to_results
        requested_line_item = line_item_resp.requested_line_item or line_item_search
    else:
        results = {}
        requested_line_item = line_item_search

    if (
        start_year is None
        and end_year is None
        and start_quarter is None
        and end_quarter is None
        and num_periods is None
        and num_periods_back is None
        and len(results) > 1
    ):
        for line_item_response in results.values():
            line_item_response.remove_all_periods_other_than_the_most_recent_one()

    resp_model = GetFinancialLineItemFromIdentifiersResp(
        identifier_results=results,
        identifier_errors=errors,
        identifier_info=id_triple_resp.identifiers_to_id_triples,
        metadata=metadata,
        data_source="Visible Alpha",
        requested_line_item=requested_line_item,
    )

    insert_source_link_note(resp_model)
    insert_fiscal_period_notes(
        calendar_type=calendar_type,
        period_type=period_type,
        resp_model=resp_model,
    )

    if metadata:
        resp_model.notes.append(
            "The result may not be an exact match. ALWAYS compare the returned"
            " `line_item_search.name` against your intent and the listed"
            " `top_ranked_alternatives`. If any alternative is a closer match to"
            " what was asked, you MUST call the tool again using that exact"
            " alternative name as the `line_item_search` query before answering."
        )

    return resp_model
