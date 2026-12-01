from collections import defaultdict
from dataclasses import dataclass
from textwrap import dedent
from typing import Any, Literal, Type, cast

import httpx2
from pydantic import BaseModel, Field

from kfinance.client.id_resolution import unified_fetch_id_triples
from kfinance.client.models.date_and_period_models import PeriodType
from kfinance.client.models.response_models import PostResponse
from kfinance.client.permission_models import Permission
from kfinance.domains.line_items.line_item_models import CalendarType, LineItemResp
from kfinance.domains.line_items.line_item_tools import (
    CAPITAL_IQ_LINE_ITEM_PERMISSIONS,
    SNL_LINE_ITEM_PERMISSIONS,
    VISIBLE_ALPHA_LINE_ITEM_PERMISSIONS,
    BaseFinancialLineItemFromIdentifiersArgs,
)
from kfinance.domains.line_items.response_notes import insert_source_link_note
from kfinance.integrations.tool_calling.tool_calling_models import (
    KfinanceTool,
    ToolRespWithIdInfoAndErrors,
    ValidQuarter,
)


class GetSnlBankRegFinancialLineItemFromIdentifiersArgs(BaseFinancialLineItemFromIdentifiersArgs):
    line_item_search: str = Field(
        description=(
            "The financial metric or regulatory data point to retrieve from bank regulatory "
            "filings (Call Reports, Y-9C, Y-9LP/SP, NCUA 5300/5310). Use descriptive natural "
            "language. Preserve the "
            "specificity of what the user asked for. When the user names several distinct items, "
            "make a separate call per item."
        ),
    )
    period_type: PeriodType | None = Field(
        default=None, description="The period type (annual, quarterly, ltm, or ytd)"
    )
    start_quarter: ValidQuarter | None = Field(
        default=None, description="Starting quarter (1-4). Used with quarterly, ltm, and ytd."
    )
    end_quarter: ValidQuarter | None = Field(
        default=None, description="Ending quarter (1-4). Used with quarterly, ltm, and ytd."
    )


SNL_ALTERNATIVES_NOTE = (
    "The result may not be an exact match. ALWAYS compare the returned"
    " `requested_line_item` against your intent and the listed"
    " `line_item_matches`. If any alternative is a closer match to"
    " what was asked, you MUST call the tool again using that exact"
    " alternative name as the `line_item_search` query before answering."
)


class SnlLineItemMatch(BaseModel):
    """One ranked search match, with the requested companies that report it."""

    dataitem_id: int
    name: str
    description: str
    company_ids: list[int]


class SnlLineItemPostResp(PostResponse[LineItemResp]):
    """The `/line_item/snl` response body."""

    requested_line_item: str
    # Ranked matches, the selected line item first.
    line_item_matches: list[SnlLineItemMatch] | None = None


class SnlLineItemMatchForIdentifiers(BaseModel):
    """A search match, with `company_ids` mapped back to the identifiers the caller passed."""

    dataitem_id: int
    name: str
    description: str
    identifiers: list[str]


class GetSnlBankRegFinancialLineItemFromIdentifiersResp(ToolRespWithIdInfoAndErrors[LineItemResp]):
    notes: list[str] = Field(default_factory=list)
    data_source: str
    requested_line_item: str
    line_item_matches: list[SnlLineItemMatchForIdentifiers] = Field(default_factory=list)


_SNL_DESCRIPTION_INTRO = dedent("""
        Get commonly used financial metrics for banks from their regulatory filings, using
        semantic search. The freeform `line_item_search` query is matched against S&P SNL's
        bank regulatory (BankReg) catalog, which covers Call Report Financials - 031, 041, 051,
        Holding Companies Financials - Y-9C, Large/Small Parent Financials - Y-9LP and Y-9SP,
        Credit Union and Corporate Credit Union Financials - 5300, 5310.

        This is the default tool for financial metrics of a commercial bank, bank holding company,
        savings institution, or credit union: both regulatory metrics (capital ratios, deposits,
        nonperforming loans, allowance for credit losses, loan composition) and general metrics
        (total revenue, net income, net interest income, total assets).
""").strip()
_SNL_DESCRIPTION_BODY = dedent("""
        Holding company vs. bank subsidiary:
        - A holding company (e.g. "JPMorgan Chase", "JPM") and its bank subsidiary
          (e.g. "JPMorgan Chase Bank, N.A.") file separately and report different figures.
        - Default to the identifier the user gave, which is usually the holding company.
        - When the user refers to the bank itself ("JPM bank", "Chase Bank", a charter or
          "N.A."), pass the subsidiary's full legal name as the identifier.

        - `line_item_matches` in the response lists the top semantic matches with which
          companies report each. Check it to verify the selected metric is correct and to
          find alternatives if the top match is not what was intended.
        - Returns reported (actual, historical) regulatory filing figures only.
        - BankReg fiscal and calendar periods are always aligned: FY2026Q2 = the quarter
          ending 2026-06-30. `calendar_type` only changes the period key prefix (FY vs CY).
        - Only dollar amounts carry a currency; ratios, counts, and percentages do not.
        - When possible, pass multiple identifiers in a single call.
        - To fetch the most recent value, leave all time parameters as null.
        - To filter by time, use either absolute time (start_year, end_year, start_quarter,
          end_quarter) OR relative time (num_periods, num_periods_back)—but not both.
        - For time spans like "ltm 2024 q2" or "ytd 2024 q2", use the following syntax:
          - "ltm 2024 Q2" -> "period_type": "ltm", "start_year": 2024, "start_quarter": 2, "end_year": 2024, "end_quarter": 2
          - "ytd 2025 Q3" -> "period_type": "ytd", "start_year": 2025, "start_quarter": 3, "end_year": 2025, "end_quarter": 3
          - "ltm 2025 Q2 and Q3" -> "period_type": "ltm", "start_year": 2025, "start_quarter": 2, "end_year": 2025, "end_quarter": 3
        - When the user asks for a share or ratio ("X share", "X to Y ratio", "X over Y"), search
          for the ratio itself rather than its components or absolute values. For example, for
          "nontransaction vs transaction deposits share", search "nontransaction deposits share"
          and "transaction deposits share".

        Examples:
        Query: "Total revenue for JPMorgan Chase quarterly"
        Function: get_snl_bankreg_financial_line_item_from_identifiers(line_item_search="total revenue", identifiers=["JPMorgan Chase"], period_type="quarterly")

        Query: "Total deposits for JPM bank"
        Note: "JPM bank" refers to the subsidiary, so pass its full legal name rather than "JPM bank" or the holding company.
        Function: get_snl_bankreg_financial_line_item_from_identifiers(line_item_search="total deposits", identifiers=["JPMorgan Chase Bank, N.A."])

        Query: "Tier 1 capital ratio for Wells Fargo and Bank of America for the last 5 years"
        Function: get_snl_bankreg_financial_line_item_from_identifiers(line_item_search="tier 1 capital ratio", identifiers=["Wells Fargo", "Bank of America"], period_type="annual", num_periods=5)

        Query: "Net interest income for Citigroup annual FY2025"
        Function: get_snl_bankreg_financial_line_item_from_identifiers(line_item_search="net interest income", identifiers=["Citigroup"], period_type="annual", calendar_type="fiscal", start_year=2025, end_year=2025)

        Query: "Citigroup nontransaction vs transaction deposits share 2024 quarterly"
        Function:
            get_snl_bankreg_financial_line_item_from_identifiers(line_item_search="nontransaction deposits share", identifiers=["Citigroup"], period_type="quarterly", start_year=2024, end_year=2024)
            get_snl_bankreg_financial_line_item_from_identifiers(line_item_search="transaction deposits share", identifiers=["Citigroup"], period_type="quarterly", start_year=2024, end_year=2024)

        Query: "Goldman Sachs fiduciary activities fees and total noninterest income ytd q1 2024"
        Function:
            get_snl_bankreg_financial_line_item_from_identifiers(line_item_search="fiduciary activities fees", identifiers=["Goldman Sachs"], period_type="ytd", start_year=2024, start_quarter=1, end_year=2024, end_quarter=1)
            get_snl_bankreg_financial_line_item_from_identifiers(line_item_search="total noninterest income", identifiers=["Goldman Sachs"], period_type="ytd", start_year=2024, start_quarter=1, end_year=2024, end_quarter=1)

        Query: "Wells Fargo insurance underwriting income vs other insurance income share ltm q2 and q3 2025"
        Function:
            get_snl_bankreg_financial_line_item_from_identifiers(line_item_search="insurance underwriting income share", identifiers=["Wells Fargo"], period_type="ltm", start_year=2025, start_quarter=2, end_year=2025, end_quarter=3)
            get_snl_bankreg_financial_line_item_from_identifiers(line_item_search="other insurance income share", identifiers=["Wells Fargo"], period_type="ltm", start_year=2025, start_quarter=2, end_year=2025, end_quarter=3)
""").strip()


@dataclass(frozen=True, kw_only=True)
class AlternativeLineItemTool:
    """Another line-item tool the SNL description can refer the model to."""

    permissions: set[Permission]
    data_source: str
    tool_name: str


_SNL_ALTERNATIVE_TOOLS = [
    AlternativeLineItemTool(
        permissions=VISIBLE_ALPHA_LINE_ITEM_PERMISSIONS,
        data_source="Visible Alpha",
        tool_name="get_visible_alpha_financial_line_item_from_identifiers",
    ),
    AlternativeLineItemTool(
        permissions=CAPITAL_IQ_LINE_ITEM_PERMISSIONS,
        data_source="Capital IQ",
        tool_name="get_financial_line_item_from_identifiers",
    ),
]


def describe_snl_tool_for_permissions(permissions: set[Permission]) -> str:
    """Build the SNL tool description, naming only the alternative tools the user can call."""
    alternatives = [tool for tool in _SNL_ALTERNATIVE_TOOLS if tool.permissions & permissions]
    if not alternatives:
        return f"{_SNL_DESCRIPTION_INTRO}\n\n{_SNL_DESCRIPTION_BODY}"
    tools = " and ".join(f"`{tool.tool_name}` ({tool.data_source})" for tool in alternatives)
    sources = " or ".join(tool.data_source for tool in alternatives)
    referral = dedent(f"""
        Use it instead of {tools} for these companies.

        Use {sources} instead for:
        - Companies that are not depository institutions, including insurers, asset managers,
          and broker-dealers.
        - A bank metric when the user explicitly asks for {sources} data, or for
          company-reported figures from earnings releases or 10-K/10-Q filings.
        - A bank that returns an error here (it may not file regulatory reports) or whose
          `line_item_matches` contain nothing close to what was asked. Only the most commonly
          used BankReg metrics are searchable.
    """).strip()
    return f"{_SNL_DESCRIPTION_INTRO} {referral}\n\n{_SNL_DESCRIPTION_BODY}"


class GetSnlBankRegFinancialLineItemFromIdentifiers(KfinanceTool):
    name: str = "get_snl_bankreg_financial_line_item_from_identifiers"
    description: str = describe_snl_tool_for_permissions(set(Permission))
    args_schema: Type[BaseModel] = GetSnlBankRegFinancialLineItemFromIdentifiersArgs
    accepted_permissions: set[Permission] | None = SNL_LINE_ITEM_PERMISSIONS

    def apply_user_permissions(self, permissions: set[Permission]) -> None:
        """Refer the model only to the line-item tools the user can call."""
        self.description = describe_snl_tool_for_permissions(permissions)

    async def _arun(
        self,
        identifiers: list[str],
        line_item_search: str,
        period_type: PeriodType | None = None,
        start_year: int | None = None,
        end_year: int | None = None,
        start_quarter: Literal["1", "2", "3", "4"] | None = None,
        end_quarter: Literal["1", "2", "3", "4"] | None = None,
        calendar_type: CalendarType | None = None,
        num_periods: int | None = None,
        num_periods_back: int | None = None,
    ) -> GetSnlBankRegFinancialLineItemFromIdentifiersResp:
        """"""
        return await get_snl_bankreg_financial_line_item_from_identifiers(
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
        )


async def fetch_snl_bankreg_line_item_from_company_ids(
    company_ids: list[int],
    line_item_search: str,
    httpx_client: httpx2.AsyncClient,
    period_type: PeriodType | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
    start_quarter: Literal[1, 2, 3, 4] | None = None,
    end_quarter: Literal[1, 2, 3, 4] | None = None,
    calendar_type: CalendarType | None = None,
    num_periods: int | None = None,
    num_periods_back: int | None = None,
) -> SnlLineItemPostResp:
    """Fetch SNL BankReg line items for a list of company IDs."""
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

    resp = await httpx_client.post(url="/line_item/snl", json=params)
    resp.raise_for_status()

    return SnlLineItemPostResp.model_validate(resp.json())


async def get_snl_bankreg_financial_line_item_from_identifiers(
    identifiers: list[str],
    line_item_search: str,
    httpx_client: httpx2.AsyncClient,
    period_type: PeriodType | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
    start_quarter: Literal[1, 2, 3, 4] | None = None,
    end_quarter: Literal[1, 2, 3, 4] | None = None,
    calendar_type: CalendarType | None = None,
    num_periods: int | None = None,
    num_periods_back: int | None = None,
) -> GetSnlBankRegFinancialLineItemFromIdentifiersResp:
    """Fetch SNL BankReg financial line items for all identifiers."""
    id_triple_resp = await unified_fetch_id_triples(
        identifiers=identifiers, httpx_client=httpx_client
    )
    errors: dict[str, list[str]] = defaultdict(list)
    for identifier, error in id_triple_resp.errors.items():
        errors[identifier].append(error)

    results: dict[str, LineItemResp] = {}
    requested_line_item = line_item_search
    line_item_matches: list[SnlLineItemMatchForIdentifiers] = []
    if id_triple_resp.company_ids:
        snl_resp = await fetch_snl_bankreg_line_item_from_company_ids(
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
        )

        for company_id_str, error in snl_resp.errors.items():
            original_identifier = id_triple_resp.get_identifier_from_company_id(int(company_id_str))
            errors[original_identifier].append(error)

        for company_id_str, line_item_resp in snl_resp.results.items():
            original_identifier = id_triple_resp.get_identifier_from_company_id(int(company_id_str))
            results[original_identifier] = line_item_resp

        requested_line_item = snl_resp.requested_line_item
        line_item_matches = [
            SnlLineItemMatchForIdentifiers(
                dataitem_id=match.dataitem_id,
                name=match.name,
                description=match.description,
                identifiers=[
                    id_triple_resp.get_identifier_from_company_id(company_id)
                    for company_id in match.company_ids
                ],
            )
            for match in snl_resp.line_item_matches or []
        ]

    # When no date filters and multiple companies, only return the most recent value.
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

    resp_model = GetSnlBankRegFinancialLineItemFromIdentifiersResp(
        identifier_results=results,
        identifier_errors=errors,
        identifier_info=id_triple_resp.identifiers_to_id_triples,
        data_source="SNL",
        requested_line_item=requested_line_item,
        line_item_matches=line_item_matches,
    )

    insert_source_link_note(resp_model)

    if line_item_matches:
        resp_model.notes.append(SNL_ALTERNATIVES_NOTE)

    return resp_model
