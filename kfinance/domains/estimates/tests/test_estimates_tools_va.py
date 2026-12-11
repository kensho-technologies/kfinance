import httpx2
import pytest

from kfinance.conftest import SPGI_ID_TRIPLE
from kfinance.domains.estimates.estimates_models import VisibleAlphaEstimates
from kfinance.domains.estimates.estimates_tools_va import (
    fetch_visible_alpha_estimates_from_company_ids,
    get_visible_alpha_estimates_from_identifiers,
)
from kfinance.domains.line_items.line_item_models import AlternativeLineItemMetadata
from kfinance.domains.line_items.response_notes import (
    SOURCE_LINK_NOTE,
)


ESTIMATES_RESP = {
    "estimate_type": "consensus",
    "currency": "USD",
    "period_type": "quarterly",
    "periods": {
        "FY2025Q4": {
            "period_end_date": "2025-12-31",
            "estimates": [
                {"name": "iPhone Unit Sales - # of Estimates", "value": "3.000000"},
                {"name": "iPhone Unit Sales Consensus Mean", "value": "225000000.0"},
            ],
        },
        "FY2026Q1": {
            "period_end_date": "2026-03-31",
            "estimates": [
                {"name": "iPhone Unit Sales - # of Estimates", "value": "2.000000"},
                {"name": "iPhone Unit Sales Consensus Mean", "value": "215000000.0"},
            ],
        },
    },
}

VA_METADATA = {
    "top_ranked_alternatives": [
        {"parameter_name": "Mac Unit Sales Consensus Mean", "currency": None},
        {"parameter_name": "iPad Unit Sales Consensus Mean", "currency": None},
    ]
}


class TestFetchEstimatesFromCompanyIdsVa:
    @pytest.mark.asyncio
    async def test_data_source_absent_from_payload(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN we fetch estimates via the Visible Alpha function
        THEN data_source_type is not sent in the request body
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/estimates/visible_alpha").respond(
            json={
                "results": {str(SPGI_ID_TRIPLE.company_id): ESTIMATES_RESP},
                "errors": {},
                "metadata": {},
            }
        )

        resp = await fetch_visible_alpha_estimates_from_company_ids(
            company_ids=[SPGI_ID_TRIPLE.company_id],
            httpx_client=httpx_client,
            estimate_search="unit test",
        )

        assert str(SPGI_ID_TRIPLE.company_id) in resp.results
        assert "data_source_type" not in httpx2_mock.calls[-1].request.content.decode()

    @pytest.mark.asyncio
    async def test_estimate_search_included_in_payload(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN estimate_search is provided
        THEN it is included in the request payload
        """
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/estimates/visible_alpha",
            json={
                "company_ids": [SPGI_ID_TRIPLE.company_id],
                "estimate_type": "consensus",
                "estimate_search": "iPhone unit sales",
            },
        ).respond(
            json={
                "results": {str(SPGI_ID_TRIPLE.company_id): ESTIMATES_RESP},
                "errors": {},
                "metadata": {},
            }
        )

        resp = await fetch_visible_alpha_estimates_from_company_ids(
            company_ids=[SPGI_ID_TRIPLE.company_id],
            httpx_client=httpx_client,
            estimate_search="iPhone unit sales",
        )

        assert str(SPGI_ID_TRIPLE.company_id) in resp.results

    @pytest.mark.asyncio
    async def test_returns_metadata(self, httpx_client: httpx2.AsyncClient, httpx2_mock) -> None:
        """
        WHEN the API returns metadata with ranked alternatives
        THEN the metadata is parsed correctly
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/estimates/visible_alpha").respond(
            json={
                "results": {str(SPGI_ID_TRIPLE.company_id): ESTIMATES_RESP},
                "errors": {},
                "metadata": {str(SPGI_ID_TRIPLE.company_id): VA_METADATA},
            }
        )

        resp = await fetch_visible_alpha_estimates_from_company_ids(
            company_ids=[SPGI_ID_TRIPLE.company_id],
            httpx_client=httpx_client,
            estimate_search="unit test",
        )

        assert str(SPGI_ID_TRIPLE.company_id) in resp.metadata
        meta = resp.metadata[str(SPGI_ID_TRIPLE.company_id)]
        assert len(meta.top_ranked_alternatives) == 2
        assert meta.top_ranked_alternatives[0].parameter_name == "Mac Unit Sales Consensus Mean"


class TestGetEstimatesFromIdentifiersVa:
    @pytest.fixture
    def add_spgi_estimates_va_mock(self, httpx2_mock) -> None:
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/estimates/visible_alpha").respond(
            json={
                "results": {str(SPGI_ID_TRIPLE.company_id): ESTIMATES_RESP},
                "errors": {},
                "metadata": {},
            }
        )

    @pytest.mark.asyncio
    async def test_maps_result_back_to_identifier(
        self,
        httpx_client: httpx2.AsyncClient,
        add_spgi_estimates_va_mock: None,
    ) -> None:
        """
        WHEN we request Visible Alpha estimates for SPGI
        THEN the result is keyed by the original identifier
        """
        resp = await get_visible_alpha_estimates_from_identifiers(
            identifiers=["SPGI"],
            httpx_client=httpx_client,
            estimate_search="unit test",
        )

        assert "SPGI" in resp.identifier_results
        expected = VisibleAlphaEstimates.model_validate(ESTIMATES_RESP)
        assert resp.identifier_results["SPGI"] == expected
        assert resp.data_source == "Visible Alpha"

    @pytest.mark.asyncio
    async def test_unknown_identifier_surfaces_as_error(
        self,
        httpx_client: httpx2.AsyncClient,
        add_spgi_estimates_va_mock: None,
    ) -> None:
        """
        WHEN one identifier cannot be resolved
        THEN it surfaces in errors and the valid result is still returned
        """
        resp = await get_visible_alpha_estimates_from_identifiers(
            identifiers=["SPGI", "non-existent-company"],
            httpx_client=httpx_client,
            estimate_search="unit test",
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
        THEN it is mapped back to the original identifier
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/estimates/visible_alpha").respond(
            json={
                "results": {},
                "errors": {str(SPGI_ID_TRIPLE.company_id): "Company not found in Visible Alpha."},
                "metadata": {},
            }
        )

        resp = await get_visible_alpha_estimates_from_identifiers(
            identifiers=["SPGI"],
            httpx_client=httpx_client,
            estimate_search="unit test",
        )

        assert resp.identifier_results == {}
        assert any("SPGI" in e for e in resp.errors)

    @pytest.mark.asyncio
    async def test_metadata_alternative_note_added(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN the API returns metadata
        THEN a note reminding the LLM to check estimate_search alternatives is appended
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/estimates/visible_alpha").respond(
            json={
                "results": {str(SPGI_ID_TRIPLE.company_id): ESTIMATES_RESP},
                "errors": {},
                "metadata": {str(SPGI_ID_TRIPLE.company_id): VA_METADATA},
            }
        )

        resp = await get_visible_alpha_estimates_from_identifiers(
            identifiers=["SPGI"],
            httpx_client=httpx_client,
            estimate_search="unit test",
        )

        assert any("estimate_search" in note for note in resp.notes)

    @pytest.mark.asyncio
    async def test_no_metadata_no_alternative_note(
        self,
        httpx_client: httpx2.AsyncClient,
        add_spgi_estimates_va_mock: None,
    ) -> None:
        """
        WHEN the API returns no metadata
        THEN no alternatives note is added
        """
        resp = await get_visible_alpha_estimates_from_identifiers(
            identifiers=["SPGI"],
            httpx_client=httpx_client,
            estimate_search="unit test",
        )

        assert all("estimate_search" not in note for note in resp.notes)

    @pytest.mark.asyncio
    async def test_source_link_note_always_present(
        self,
        httpx_client: httpx2.AsyncClient,
        add_spgi_estimates_va_mock: None,
    ) -> None:
        """
        WHEN we get a valid Visible Alpha estimates result
        THEN the source link note is always included so the LLM formats sources as links
        """
        resp = await get_visible_alpha_estimates_from_identifiers(
            identifiers=["SPGI"],
            httpx_client=httpx_client,
            estimate_search="unit test",
        )

        assert SOURCE_LINK_NOTE in resp.notes

    # VA Estimates can use calendar periods, they are not always fiscal.
    # I'm deep-sixing this test for now.
    # @pytest.mark.asyncio
    # async def test_fiscal_period_notes_always_present(
    #     self,
    #     httpx_client: httpx2.AsyncClient,
    #     add_spgi_estimates_va_mock: None,
    # ) -> None:
    #     """
    #     WHEN we get a valid Visible Alpha estimates result
    #     THEN fiscal period notes are included (estimates are always fiscal)
    #     """
    #     resp = await get_visible_alpha_estimates_from_identifiers(
    #         identifiers=["SPGI"],
    #         httpx_client=httpx_client,
    #     )
    #
    #     assert FISCAL_PERIOD_WARNING in resp.notes
    #     assert FISCAL_YEAR_TERMINOLOGY_WARNING in resp.notes

    @pytest.mark.asyncio
    async def test_metadata_keyed_by_identifier(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN the API returns metadata keyed by company_id
        THEN the response metadata is re-keyed to the original identifier
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/estimates/visible_alpha").respond(
            json={
                "results": {str(SPGI_ID_TRIPLE.company_id): ESTIMATES_RESP},
                "errors": {},
                "metadata": {str(SPGI_ID_TRIPLE.company_id): VA_METADATA},
            }
        )

        resp = await get_visible_alpha_estimates_from_identifiers(
            identifiers=["SPGI"],
            httpx_client=httpx_client,
            estimate_search="unit test",
        )

        assert "SPGI" in resp.metadata
        assert isinstance(resp.metadata["SPGI"], AlternativeLineItemMetadata)
