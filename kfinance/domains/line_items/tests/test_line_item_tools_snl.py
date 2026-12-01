import json
from typing import Any

import httpx2
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import ValidationError
import pytest
from respx import Route, Router
from syrupy.assertion import SnapshotAssertion

from kfinance.client.kfinance import Client
from kfinance.client.models.date_and_period_models import PeriodType
from kfinance.conftest import NON_EXISTENT_ERROR, SPGI_ID_TRIPLE
from kfinance.domains.line_items.line_item_models import CalendarType, LineItemResp
from kfinance.domains.line_items.line_item_tools_snl import (
    SNL_ALTERNATIVES_NOTE,
    GetSnlBankRegFinancialLineItemFromIdentifiers,
    GetSnlBankRegFinancialLineItemFromIdentifiersResp,
    SnlLineItemMatchForIdentifiers,
    fetch_snl_bankreg_line_item_from_company_ids,
    get_snl_bankreg_financial_line_item_from_identifiers,
)
from kfinance.domains.line_items.response_notes import (
    FISCAL_PERIOD_WARNING,
    FISCAL_YEAR_TERMINOLOGY_WARNING,
    SOURCE_LINK_NOTE,
)
from kfinance.domains.line_items.tests.line_item_profiles import (
    description_diff_from_base_profile,
    description_for_profile,
    profiles_granting,
)


SNL_URL = "https://kfinance.kensho.com/api/v1/line_item/snl"
IDS_URL = "https://kfinance.kensho.com/api/v1/ids"
SPGI_ID = str(SPGI_ID_TRIPLE.company_id)

LINE_ITEM_RESP = {
    "currency": "USD",
    "periods": {
        "FY2025Q1": {
            "period_end_date": "2025-03-31",
            "num_months": 3,
            "line_item": {"name": "Total Deposits", "value": "100.0", "sources": []},
        },
        "FY2025Q2": {
            "period_end_date": "2025-06-30",
            "num_months": 3,
            "line_item": {"name": "Total Deposits", "value": "110.0", "sources": []},
        },
    },
}

MATCH = {
    "dataitem_id": 123,
    "name": "(123) Total Deposits",
    "description": "Total deposits held",
    "company_ids": [1, 2],
}


def mock_snl(httpx2_mock: Router, **payload: Any) -> Route:
    """Mock the SNL endpoint with a valid response body, overridden by `payload`."""
    body = {"results": {}, "errors": {}, "requested_line_item": "Total Deposits", **payload}
    return httpx2_mock.post(SNL_URL).respond(json=body)


def sent_payload(route: Route) -> dict:
    return json.loads(route.calls.last.request.content)


async def get_line_item(
    httpx_client: httpx2.AsyncClient, identifiers: list[str], **kwargs: Any
) -> GetSnlBankRegFinancialLineItemFromIdentifiersResp:
    return await get_snl_bankreg_financial_line_item_from_identifiers(
        identifiers=identifiers,
        line_item_search="total deposits",
        httpx_client=httpx_client,
        **kwargs,
    )


class TestFetchSnlBankRegLineItemFromCompanyIds:
    @pytest.mark.asyncio
    async def test_unset_params_are_omitted(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock: Router
    ) -> None:
        route = mock_snl(httpx2_mock)

        await fetch_snl_bankreg_line_item_from_company_ids(
            company_ids=[1], line_item_search="total deposits", httpx_client=httpx_client
        )

        assert sent_payload(route) == {"company_ids": [1], "line_item_search": "total deposits"}

    @pytest.mark.asyncio
    async def test_all_params_are_serialized(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock: Router
    ) -> None:
        route = mock_snl(httpx2_mock)

        await fetch_snl_bankreg_line_item_from_company_ids(
            company_ids=[1, 2],
            line_item_search="total deposits",
            httpx_client=httpx_client,
            period_type=PeriodType.quarterly,
            start_year=2024,
            end_year=2025,
            start_quarter=1,
            end_quarter=4,
            calendar_type=CalendarType.fiscal,
            num_periods=3,
            num_periods_back=1,
        )

        assert sent_payload(route) == {
            "company_ids": [1, 2],
            "line_item_search": "total deposits",
            "period_type": "quarterly",
            "start_year": 2024,
            "end_year": 2025,
            "start_quarter": 1,
            "end_quarter": 4,
            "calendar_type": "fiscal",
            "num_periods": 3,
            "num_periods_back": 1,
        }


class TestGetSnlBankRegFinancialLineItemFromIdentifiers:
    @pytest.mark.asyncio
    async def test_results_keyed_by_identifier(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock: Router
    ) -> None:
        mock_snl(httpx2_mock, results={SPGI_ID: LINE_ITEM_RESP})

        resp = await get_line_item(httpx_client, ["SPGI"])

        assert resp.identifier_results == {"SPGI": LineItemResp.model_validate(LINE_ITEM_RESP)}
        assert resp.identifier_info["SPGI"] == SPGI_ID_TRIPLE
        assert resp.data_source == "SNL"

    @pytest.mark.asyncio
    async def test_requested_line_item_comes_from_api(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock: Router
    ) -> None:
        mock_snl(httpx2_mock, results={SPGI_ID: LINE_ITEM_RESP}, requested_line_item="Deposits")

        resp = await get_line_item(httpx_client, ["SPGI"])

        assert resp.requested_line_item == "Deposits"

    @pytest.mark.asyncio
    async def test_line_item_matches_keyed_by_identifier(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock: Router
    ) -> None:
        mock_snl(httpx2_mock, results={"1": LINE_ITEM_RESP}, line_item_matches=[MATCH])

        resp = await get_line_item(httpx_client, ["C_1", "C_2"])

        assert resp.line_item_matches == [
            SnlLineItemMatchForIdentifiers(
                dataitem_id=123,
                name="(123) Total Deposits",
                description="Total deposits held",
                identifiers=["C_1", "C_2"],
            )
        ]

    @pytest.mark.asyncio
    async def test_server_error_keeps_other_results(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock: Router
    ) -> None:
        mock_snl(
            httpx2_mock,
            results={"1": LINE_ITEM_RESP},
            errors={"2": "C_2 does not file regulatory reports."},
        )

        resp = await get_line_item(httpx_client, ["C_1", "C_2"])

        assert list(resp.identifier_results) == ["C_1"]
        assert resp.identifier_errors == {"C_2": ["C_2 does not file regulatory reports."]}

    @pytest.mark.asyncio
    async def test_unresolvable_identifier_keeps_other_results(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock: Router
    ) -> None:
        route = mock_snl(httpx2_mock, results={SPGI_ID: LINE_ITEM_RESP})

        resp = await get_line_item(httpx_client, ["SPGI", "non-existent-company"])

        assert sent_payload(route)["company_ids"] == [SPGI_ID_TRIPLE.company_id]
        assert list(resp.identifier_results) == ["SPGI"]
        assert len(resp.errors) == 1
        assert "NON-EXISTENT-COMPANY" in resp.errors[0]

    @pytest.mark.asyncio
    async def test_no_resolvable_identifier_skips_snl_call(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock: Router
    ) -> None:
        unresolvable = ["bad-1", "bad-2"]
        httpx2_mock.post(IDS_URL, json={"identifiers": unresolvable}).respond(
            json={"data": {identifier: NON_EXISTENT_ERROR for identifier in unresolvable}}
        )

        # No SNL route is mocked, so any call to it would fail the test.
        resp = await get_line_item(httpx_client, unresolvable)

        assert resp.identifier_results == {}
        assert resp.requested_line_item == "total deposits"
        assert resp.line_item_matches == []
        assert set(resp.identifier_errors) == set(unresolvable)

    @pytest.mark.asyncio
    async def test_multiple_companies_without_time_filter_keep_latest_period(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock: Router
    ) -> None:
        mock_snl(httpx2_mock, results={"1": LINE_ITEM_RESP, "2": LINE_ITEM_RESP})

        resp = await get_line_item(httpx_client, ["C_1", "C_2"])

        for result in resp.identifier_results.values():
            assert list(result.periods) == ["FY2025Q2"]

    @pytest.mark.asyncio
    async def test_single_company_without_time_filter_keeps_all_periods(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock: Router
    ) -> None:
        mock_snl(httpx2_mock, results={SPGI_ID: LINE_ITEM_RESP})

        resp = await get_line_item(httpx_client, ["SPGI"])

        assert len(resp.identifier_results["SPGI"].periods) == 2

    @pytest.mark.parametrize(
        "time_filter",
        [
            {"start_year": 2025},
            {"end_year": 2025},
            {"start_quarter": 1},
            {"end_quarter": 2},
            {"num_periods": 2},
            {"num_periods_back": 0},
        ],
    )
    @pytest.mark.asyncio
    async def test_multiple_companies_with_time_filter_keep_all_periods(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock: Router, time_filter: dict
    ) -> None:
        mock_snl(httpx2_mock, results={"1": LINE_ITEM_RESP, "2": LINE_ITEM_RESP})

        resp = await get_line_item(httpx_client, ["C_1", "C_2"], **time_filter)

        for result in resp.identifier_results.values():
            assert len(result.periods) == 2

    @pytest.mark.parametrize(
        "matches, expect_alternatives_note",
        [
            pytest.param([MATCH], True, id="matches"),
            pytest.param([], False, id="empty matches"),
            pytest.param(None, False, id="null matches"),
        ],
    )
    @pytest.mark.asyncio
    async def test_notes(
        self,
        httpx_client: httpx2.AsyncClient,
        httpx2_mock: Router,
        matches: list | None,
        expect_alternatives_note: bool,
    ) -> None:
        """BankReg periods always align to calendar quarters, so no fiscal-period warnings."""
        mock_snl(httpx2_mock, results={"1": LINE_ITEM_RESP}, line_item_matches=matches)

        resp = await get_line_item(httpx_client, ["C_1", "C_2"])

        assert SOURCE_LINK_NOTE in resp.notes
        assert FISCAL_PERIOD_WARNING not in resp.notes
        assert FISCAL_YEAR_TERMINOLOGY_WARNING not in resp.notes
        assert (SNL_ALTERNATIVES_NOTE in resp.notes) is expect_alternatives_note


class TestGetSnlBankRegFinancialLineItemTool:
    @pytest.fixture
    def tool(self, mock_client: Client) -> GetSnlBankRegFinancialLineItemFromIdentifiers:
        return GetSnlBankRegFinancialLineItemFromIdentifiers(kfinance_client=mock_client)

    @pytest.mark.parametrize("quarter", ["2", 2])
    @pytest.mark.asyncio
    async def test_llm_args_sent_in_api_format(
        self,
        tool: GetSnlBankRegFinancialLineItemFromIdentifiers,
        httpx2_mock: Router,
        quarter: str | int,
    ) -> None:
        route = mock_snl(httpx2_mock, results={SPGI_ID: LINE_ITEM_RESP})

        await tool.arun_without_langchain(
            identifiers=["SPGI"],
            line_item_search="total deposits",
            period_type="quarterly",
            calendar_type="fiscal",
            start_year=2025,
            start_quarter=quarter,
            end_year=2025,
            end_quarter=quarter,
        )

        payload = sent_payload(route)
        assert payload["period_type"] == "quarterly"
        assert payload["calendar_type"] == "fiscal"
        assert payload["start_quarter"] == 2
        assert payload["end_quarter"] == 2

    @pytest.mark.parametrize(
        "kwargs",
        [
            pytest.param({"identifiers": ["SPGI"]}, id="missing line_item_search"),
            pytest.param(
                {"identifiers": ["SPGI"], "line_item_search": "x", "period_type": "weekly"},
                id="invalid period_type",
            ),
        ],
    )
    @pytest.mark.asyncio
    async def test_invalid_args_rejected(
        self, tool: GetSnlBankRegFinancialLineItemFromIdentifiers, kwargs: dict
    ) -> None:
        with pytest.raises(ValidationError):
            await tool.arun_without_langchain(**kwargs)

    @pytest.mark.parametrize("status_code", [400, 503])
    @pytest.mark.asyncio
    async def test_http_error_surfaces_sanitized_message(
        self,
        tool: GetSnlBankRegFinancialLineItemFromIdentifiers,
        httpx2_mock: Router,
        status_code: int,
    ) -> None:
        httpx2_mock.post(SNL_URL).respond(status_code=status_code, text="SNL failed")

        with pytest.raises(Exception, match=f"^{status_code}: SNL failed$"):
            await tool.arun_without_langchain(identifiers=["SPGI"], line_item_search="deposits")

    @pytest.mark.asyncio
    async def test_response_is_json_serializable_without_empty_errors(
        self, tool: GetSnlBankRegFinancialLineItemFromIdentifiers, httpx2_mock: Router
    ) -> None:
        spgi_match = {**MATCH, "company_ids": [SPGI_ID_TRIPLE.company_id]}
        mock_snl(httpx2_mock, results={SPGI_ID: LINE_ITEM_RESP}, line_item_matches=[spgi_match])

        resp = await tool.arun_without_langchain(
            identifiers=["SPGI"], line_item_search="total deposits"
        )

        json.dumps(resp)
        assert "errors" not in resp
        assert resp["data_source"] == "SNL"
        assert "SPGI" in resp["results"]


def test_default_tool_definition_snapshot(mock_client: Client, snapshot: SnapshotAssertion) -> None:
    """The name, description, and argument schema served when no user permissions apply."""
    tool = GetSnlBankRegFinancialLineItemFromIdentifiers(kfinance_client=mock_client)
    assert convert_to_openai_tool(tool) == snapshot


def test_description_for_own_source_snapshot(
    mock_client: Client, snapshot: SnapshotAssertion
) -> None:
    """The description served to a user entitled only to this tool's data source."""
    base_profile = profiles_granting(GetSnlBankRegFinancialLineItemFromIdentifiers)[0]
    description = description_for_profile(
        tool_cls=GetSnlBankRegFinancialLineItemFromIdentifiers,
        profile=base_profile,
        client=mock_client,
    )
    assert description == snapshot


@pytest.mark.parametrize(
    "profile", profiles_granting(GetSnlBankRegFinancialLineItemFromIdentifiers)[1:], ids="+".join
)
def test_description_diff_for_profile_snapshot(
    mock_client: Client, profile: tuple[str, ...], snapshot: SnapshotAssertion
) -> None:
    """How the description changes for users entitled to more data sources than this tool's."""
    diff = description_diff_from_base_profile(
        tool_cls=GetSnlBankRegFinancialLineItemFromIdentifiers, profile=profile, client=mock_client
    )
    assert diff == snapshot
