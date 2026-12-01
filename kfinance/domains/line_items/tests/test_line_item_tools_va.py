import httpx2
from langchain_core.utils.function_calling import convert_to_openai_tool
import pytest
from syrupy.assertion import SnapshotAssertion

from kfinance.client.kfinance import Client
from kfinance.conftest import SPGI_ID_TRIPLE
from kfinance.domains.companies.company_models import COMPANY_ID_PREFIX
from kfinance.domains.line_items.line_item_models import (
    AlternativeLineItemMetadata,
    LineItemResp,
)
from kfinance.domains.line_items.line_item_tools_va import (
    GetVisibleAlphaFinancialLineItemFromIdentifiers,
    fetch_visible_alpha_line_item_from_company_ids,
    get_visible_alpha_financial_line_item_from_identifiers,
)
from kfinance.domains.line_items.response_notes import (
    SOURCE_LINK_NOTE,
)
from kfinance.domains.line_items.tests.line_item_profiles import (
    description_diff_from_base_profile,
    description_for_profile,
    profiles_granting,
)


LINE_ITEM_RESP = {
    "currency": "USD",
    "periods": {
        "CY2022": {
            "period_end_date": "2022-12-31",
            "num_months": 12,
            "line_item": {"name": "iPhone Revenue", "value": "205489000000.0", "sources": []},
        },
        "CY2023": {
            "period_end_date": "2023-12-31",
            "num_months": 12,
            "line_item": {"name": "iPhone Revenue", "value": "200583000000.0", "sources": []},
        },
    },
}

VA_METADATA = {
    "top_ranked_alternatives": [
        {"parameter_name": "Mac Revenue", "currency": "USD"},
        {"parameter_name": "Services Revenue", "currency": "USD"},
    ]
}


class TestFetchLineItemFromCompanyIdsVa:
    @pytest.mark.asyncio
    async def test_data_source_absent_from_payload(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN we fetch a line item via the Visible Alpha function
        THEN data_source_type is not sent in the request body
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/line_item/visible_alpha").respond(
            json={
                "results": {str(SPGI_ID_TRIPLE.company_id): LINE_ITEM_RESP},
                "errors": {},
                "metadata": {},
            }
        )

        resp = await fetch_visible_alpha_line_item_from_company_ids(
            company_ids=[SPGI_ID_TRIPLE.company_id],
            line_item_search="iPhone revenue",
            httpx_client=httpx_client,
        )

        assert str(SPGI_ID_TRIPLE.company_id) in resp.results
        assert "data_source_type" not in httpx2_mock.calls[-1].request.content.decode()

    @pytest.mark.asyncio
    async def test_returns_metadata(self, httpx_client: httpx2.AsyncClient, httpx2_mock) -> None:
        """
        WHEN the API returns metadata with alternatives
        THEN the metadata is parsed into AlternativeLineItemMetadata
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/line_item/visible_alpha").respond(
            json={
                "results": {str(SPGI_ID_TRIPLE.company_id): LINE_ITEM_RESP},
                "errors": {},
                "metadata": {str(SPGI_ID_TRIPLE.company_id): VA_METADATA},
            }
        )

        resp = await fetch_visible_alpha_line_item_from_company_ids(
            company_ids=[SPGI_ID_TRIPLE.company_id],
            line_item_search="iPhone revenue",
            httpx_client=httpx_client,
        )

        assert str(SPGI_ID_TRIPLE.company_id) in resp.metadata
        meta = resp.metadata[str(SPGI_ID_TRIPLE.company_id)]
        assert len(meta.top_ranked_alternatives) == 2
        assert meta.top_ranked_alternatives[0].parameter_name == "Mac Revenue"


class TestGetFinancialLineItemFromIdentifiersVa:
    @pytest.fixture
    def add_spgi_line_item_va_mock(self, httpx2_mock) -> None:
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/line_item/visible_alpha").respond(
            json={
                "results": {str(SPGI_ID_TRIPLE.company_id): LINE_ITEM_RESP},
                "errors": {},
                "metadata": {},
            }
        )

    @pytest.mark.asyncio
    async def test_maps_result_back_to_identifier(
        self,
        httpx_client: httpx2.AsyncClient,
        add_spgi_line_item_va_mock: None,
    ) -> None:
        """
        WHEN we request a Visible Alpha line item for SPGI
        THEN the result is keyed by the original identifier, not the company_id
        """
        resp = await get_visible_alpha_financial_line_item_from_identifiers(
            identifiers=["SPGI"],
            line_item_search="iPhone revenue",
            httpx_client=httpx_client,
        )

        assert "SPGI" in resp.identifier_results
        expected = LineItemResp.model_validate(LINE_ITEM_RESP)
        assert resp.identifier_results["SPGI"] == expected
        assert resp.data_source == "Visible Alpha"

    @pytest.mark.asyncio
    async def test_requested_line_item_from_api(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN the API returns requested_line_item
        THEN the tool response uses the API value rather than the input parameter
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/line_item/visible_alpha").respond(
            json={
                "results": {str(SPGI_ID_TRIPLE.company_id): LINE_ITEM_RESP},
                "errors": {},
                "metadata": {},
                "requested_line_item": "iPhone revenue",
            }
        )

        resp = await get_visible_alpha_financial_line_item_from_identifiers(
            identifiers=["SPGI"],
            line_item_search="iphone rev",
            httpx_client=httpx_client,
        )

        assert resp.requested_line_item == "iPhone revenue"

    @pytest.mark.asyncio
    async def test_requested_line_item_falls_back_to_input(
        self,
        httpx_client: httpx2.AsyncClient,
        add_spgi_line_item_va_mock: None,
    ) -> None:
        """
        WHEN the API does not return requested_line_item (old server)
        THEN the tool response uses the input parameter as fallback
        """
        resp = await get_visible_alpha_financial_line_item_from_identifiers(
            identifiers=["SPGI"],
            line_item_search="iPhone revenue",
            httpx_client=httpx_client,
        )

        assert resp.requested_line_item == "iPhone revenue"

    @pytest.mark.asyncio
    async def test_unknown_identifier_surfaces_as_error(
        self,
        httpx_client: httpx2.AsyncClient,
        add_spgi_line_item_va_mock: None,
    ) -> None:
        """
        WHEN one identifier cannot be resolved
        THEN it surfaces in errors and the valid result is still returned
        """
        resp = await get_visible_alpha_financial_line_item_from_identifiers(
            identifiers=["SPGI", "non-existent-company"],
            line_item_search="iPhone revenue",
            httpx_client=httpx_client,
        )

        assert "SPGI" in resp.identifier_results
        assert len(resp.errors) == 1
        assert "NON-EXISTENT-COMPANY" in resp.errors[0]

    @pytest.mark.asyncio
    async def test_api_error_mapped_back_to_identifier(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN the API returns an error keyed by company_id
        THEN it is mapped back to the original identifier in the response
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/line_item/visible_alpha").respond(
            json={
                "results": {},
                "errors": {str(SPGI_ID_TRIPLE.company_id): "Company not found in Visible Alpha."},
                "metadata": {},
            }
        )

        resp = await get_visible_alpha_financial_line_item_from_identifiers(
            identifiers=["SPGI"],
            line_item_search="iPhone revenue",
            httpx_client=httpx_client,
        )

        assert resp.identifier_results == {}
        assert any("SPGI" in e for e in resp.errors)

    @pytest.mark.asyncio
    async def test_metadata_alternative_note_added(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN the API returns metadata
        THEN a note reminding the LLM to check alternatives is appended
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/line_item/visible_alpha").respond(
            json={
                "results": {str(SPGI_ID_TRIPLE.company_id): LINE_ITEM_RESP},
                "errors": {},
                "metadata": {str(SPGI_ID_TRIPLE.company_id): VA_METADATA},
            }
        )

        resp = await get_visible_alpha_financial_line_item_from_identifiers(
            identifiers=["SPGI"],
            line_item_search="iPhone revenue",
            httpx_client=httpx_client,
        )

        assert any("top_ranked_alternatives" in note for note in resp.notes)

    @pytest.mark.asyncio
    async def test_no_metadata_no_alternative_note(
        self,
        httpx_client: httpx2.AsyncClient,
        add_spgi_line_item_va_mock: None,
    ) -> None:
        """
        WHEN the API returns no metadata
        THEN no alternatives note is added
        """
        resp = await get_visible_alpha_financial_line_item_from_identifiers(
            identifiers=["SPGI"],
            line_item_search="iPhone revenue",
            httpx_client=httpx_client,
        )

        assert all("top_ranked_alternatives" not in note for note in resp.notes)

    @pytest.mark.asyncio
    async def test_source_link_note_always_present(
        self,
        httpx_client: httpx2.AsyncClient,
        add_spgi_line_item_va_mock: None,
    ) -> None:
        """
        WHEN we get a valid Visible Alpha line item result
        THEN the source link note is always included
        """
        resp = await get_visible_alpha_financial_line_item_from_identifiers(
            identifiers=["SPGI"],
            line_item_search="iPhone revenue",
            httpx_client=httpx_client,
        )

        assert SOURCE_LINK_NOTE in resp.notes

    @pytest.mark.asyncio
    async def test_most_recent_trimmed_for_multi_company(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN requesting multiple companies with no date filters
        THEN only the most recent period is kept per company
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/line_item/visible_alpha").respond(
            json={
                "results": {"1": LINE_ITEM_RESP, "2": LINE_ITEM_RESP},
                "errors": {},
                "metadata": {},
            }
        )

        resp = await get_visible_alpha_financial_line_item_from_identifiers(
            identifiers=[f"{COMPANY_ID_PREFIX}1", f"{COMPANY_ID_PREFIX}2"],
            line_item_search="iPhone revenue",
            httpx_client=httpx_client,
        )

        for result in resp.identifier_results.values():
            assert len(result.periods) == 1

    @pytest.mark.asyncio
    async def test_metadata_keyed_by_identifier(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN the API returns metadata keyed by company_id
        THEN the response metadata is re-keyed to the original identifier
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/line_item/visible_alpha").respond(
            json={
                "results": {str(SPGI_ID_TRIPLE.company_id): LINE_ITEM_RESP},
                "errors": {},
                "metadata": {str(SPGI_ID_TRIPLE.company_id): VA_METADATA},
            }
        )

        resp = await get_visible_alpha_financial_line_item_from_identifiers(
            identifiers=["SPGI"],
            line_item_search="iPhone revenue",
            httpx_client=httpx_client,
        )

        assert "SPGI" in resp.metadata
        assert isinstance(resp.metadata["SPGI"], AlternativeLineItemMetadata)


def test_default_tool_definition_snapshot(mock_client: Client, snapshot: SnapshotAssertion) -> None:
    """The name, description, and argument schema served when no user permissions apply."""
    tool = GetVisibleAlphaFinancialLineItemFromIdentifiers(kfinance_client=mock_client)
    assert convert_to_openai_tool(tool) == snapshot


def test_description_for_own_source_snapshot(
    mock_client: Client, snapshot: SnapshotAssertion
) -> None:
    """The description served to a user entitled only to this tool's data source."""
    base_profile = profiles_granting(GetVisibleAlphaFinancialLineItemFromIdentifiers)[0]
    description = description_for_profile(
        tool_cls=GetVisibleAlphaFinancialLineItemFromIdentifiers,
        profile=base_profile,
        client=mock_client,
    )
    assert description == snapshot


@pytest.mark.parametrize(
    "profile", profiles_granting(GetVisibleAlphaFinancialLineItemFromIdentifiers)[1:], ids="+".join
)
def test_description_diff_for_profile_snapshot(
    mock_client: Client, profile: tuple[str, ...], snapshot: SnapshotAssertion
) -> None:
    """How the description changes for users entitled to more data sources than this tool's."""
    diff = description_diff_from_base_profile(
        tool_cls=GetVisibleAlphaFinancialLineItemFromIdentifiers,
        profile=profile,
        client=mock_client,
    )
    assert diff == snapshot
