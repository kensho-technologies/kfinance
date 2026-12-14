from datetime import datetime, timezone
import json

import httpx2
from pydantic import ValidationError
import pytest

from kfinance.domains.ratings.ratings_models import (
    EntityInfo,
    IssuerRatings,
    IssuerRatingTypeData,
    RatingDetail,
    RatingTypeData,
    RevenueSource,
    RevenueSources,
    RevenueSourceSecurities,
    SecurityRatings,
)
from kfinance.domains.ratings.ratings_tools import (
    RATINGS_MAX_REVENUE_SOURCE_IDS,
    RATINGS_MAX_SECURITY_IDENTIFIERS,
    GetIssuerRatingsFromIdentifiersResp,
    GetRevenueSourcesFromIdentifiersResp,
    GetSecuritiesFromRevenueSourceIdsArgs,
    GetSecuritiesFromRevenueSourceIdsResp,
    GetSecurityRatingsFromIdentifiersArgs,
    GetSecurityRatingsFromIdentifiersResp,
    fetch_issuer_ratings_from_identifiers,
    fetch_revenue_sources_from_identifiers,
    fetch_securities_from_revenue_source_ids,
    fetch_security_ratings_from_identifiers,
    get_issuer_ratings_from_identifiers,
    get_revenue_sources_from_identifiers,
    get_securities_from_revenue_source_ids,
    get_security_ratings_from_identifiers,
)


# Mock entity info for SPGI
SPGI_ENTITY_INFO = EntityInfo(
    entity_id=21719,
    entity_name="S&P Global Inc.",
    ticker="NYSE:SPGI",
    country="USA",
)


@pytest.fixture
def add_spgi_resolve_entities_mock_resp(httpx2_mock) -> None:
    """Add mock response for resolving SPGI identifier."""
    httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/resolve_entities/").respond(
        json={
            "data": {
                "SPGI": {
                    "entity_id": 21719,
                    "entity_name": "S&P Global Inc.",
                    "ticker": "NYSE:SPGI",
                    "country": "USA",
                },
                "non-existent-company": {
                    "error": "No identification triple found for the provided identifier: NON-EXISTENT-COMPANY of type: ticker"
                },
            }
        }
    )


@pytest.fixture
def add_spgi_ratings_mock_resp(httpx2_mock) -> None:
    """Add mock response for SPGI issuer ratings."""
    httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/issuer_ratings/").respond(
        json={
            "results": {
                "21719": {
                    "ratings": {
                        "ICR": {
                            "FCLONG": {
                                "source": "S&P Global",
                                "last_review_date": "2025-05-22T01:13:55Z",
                                "latest": {
                                    "rating": "AA+",
                                    "rating_datetime": "2013-04-23T16:35:10Z",
                                    "rating_action_word": "New Rating",
                                    "credit_watch": None,
                                    "credit_watch_datetime": None,
                                    "outlook": "Stable",
                                    "outlook_datetime": "2013-04-23T16:35:10Z",
                                },
                                "history": [],
                            }
                        }
                    }
                }
            },
            "errors": {},
        }
    )


@pytest.fixture
def add_security_ratings_mock_resp(httpx2_mock) -> None:
    """Add mock response for security ratings."""
    httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/security_ratings/").respond(
        json={
            "results": {
                "123456789": {
                    "ciq_security_id": 123456789,
                    "ratings": {
                        "FCLONG": {
                            "latest": {
                                "rating": "AA+",
                                "rating_datetime": "2013-04-23T16:35:10Z",
                                "rating_action_word": "New Rating",
                                "credit_watch": None,
                                "credit_watch_datetime": None,
                                "outlook": "Stable",
                                "outlook_datetime": "2013-04-23T16:35:10Z",
                            },
                            "history": [],
                            "source": "S&P Global",
                        }
                    },
                }
            },
            "errors": {},
        }
    )


class TestRatings:
    expected_spgi_ratings_response = IssuerRatings(
        ratings={
            "ICR": {
                "FCLONG": IssuerRatingTypeData(
                    source="S&P Global",
                    last_review_date=datetime(2025, 5, 22, 1, 13, 55, tzinfo=timezone.utc),
                    latest=RatingDetail(
                        rating="AA+",
                        rating_datetime=datetime(2013, 4, 23, 16, 35, 10, tzinfo=timezone.utc),
                        rating_action_word="New Rating",
                        credit_watch=None,
                        credit_watch_datetime=None,
                        outlook="Stable",
                        outlook_datetime=datetime(2013, 4, 23, 16, 35, 10, tzinfo=timezone.utc),
                    ),
                    history=[],
                )
            }
        }
    )

    @pytest.mark.asyncio
    async def test_fetch_issuer_ratings_from_identifiers(
        self, httpx_client: httpx2.AsyncClient, add_spgi_ratings_mock_resp: None
    ) -> None:
        """
        WHEN we request SPGI's issuer ratings (using entity_id)
        THEN we get back SPGI's ratings.
        """

        resp = await fetch_issuer_ratings_from_identifiers(
            entity_ids=[21719],
            httpx_client=httpx_client,
        )

        assert resp.results["21719"] == self.expected_spgi_ratings_response
        assert resp.errors == {}

    @pytest.mark.asyncio
    async def test_get_issuer_ratings_from_identifiers(
        self,
        httpx_client: httpx2.AsyncClient,
        add_spgi_resolve_entities_mock_resp: None,
        add_spgi_ratings_mock_resp: None,
    ) -> None:
        """
        WHEN we request ratings for SPGI and a non-existent identifier
        THEN we get back SPGI's ratings and an error for the non-existent identifier.
        """

        expected_resp = GetIssuerRatingsFromIdentifiersResp.create(
            identifier_results={"SPGI": self.expected_spgi_ratings_response},
            identifier_info={"SPGI": SPGI_ENTITY_INFO},
            errors=[
                "non-existent-company: No identification triple found for the provided identifier: NON-EXISTENT-COMPANY of type: ticker"
            ],
        )

        resp = await get_issuer_ratings_from_identifiers(
            identifiers=["SPGI", "non-existent-company"],
            httpx_client=httpx_client,
        )

        assert resp == expected_resp

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "api_error",
        [
            pytest.param("No results found.", id="no results"),
            pytest.param(
                "You do not have permission to perform this action",
                id="entity outside ratings trial",
            ),
        ],
    )
    async def test_get_issuer_ratings_with_api_error(
        self,
        api_error: str,
        httpx_client: httpx2.AsyncClient,
        httpx2_mock,
    ) -> None:
        """
        WHEN the ratings API returns an error
        THEN the error keeps the API's message and identifies what the original identifier
            resolved to.
        """
        # Mock entity resolution
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/resolve_entities/").respond(
            json={
                "data": {
                    "USA": {
                        "entity_id": 4217533,
                        "entity_name": "United States",
                        "ticker": None,
                        "country": "USA",
                    }
                }
            }
        )

        # Mock ratings API error
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/issuer_ratings/").respond(
            json={
                "results": {},
                "errors": {"4217533": api_error},
            }
        )

        expected_resp = GetIssuerRatingsFromIdentifiersResp.create(
            identifier_results={},
            identifier_info={},
            errors=[f"USA (resolved to United States, entity ID 4217533): {api_error}"],
        )

        resp = await get_issuer_ratings_from_identifiers(
            identifiers=["USA"],
            httpx_client=httpx_client,
        )

        assert resp == expected_resp

    @pytest.mark.asyncio
    async def test_identifiers_resolving_to_the_same_entity(
        self,
        httpx_client: httpx2.AsyncClient,
        httpx2_mock,
        add_spgi_ratings_mock_resp: None,
    ) -> None:
        """
        WHEN two identifiers resolve to the same entity
        THEN the entity is fetched once and both identifiers get its ratings.
        """
        spgi = SPGI_ENTITY_INFO.model_dump()
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/resolve_entities/").respond(
            json={"data": {"SPGI": spgi, "S&P Global": spgi}}
        )

        expected_resp = GetIssuerRatingsFromIdentifiersResp.create(
            identifier_results={
                "SPGI": self.expected_spgi_ratings_response,
                "S&P Global": self.expected_spgi_ratings_response,
            },
            identifier_info={"SPGI": SPGI_ENTITY_INFO, "S&P Global": SPGI_ENTITY_INFO},
            errors=[],
        )

        resp = await get_issuer_ratings_from_identifiers(
            identifiers=["SPGI", "S&P Global"],
            httpx_client=httpx_client,
        )

        assert resp == expected_resp
        assert json.loads(httpx2_mock.calls[-1].request.content) == {"entity_ids": [21719]}

    @pytest.mark.asyncio
    async def test_result_for_an_unrequested_entity_is_dropped(
        self,
        httpx_client: httpx2.AsyncClient,
        httpx2_mock,
        add_spgi_resolve_entities_mock_resp: None,
    ) -> None:
        """
        WHEN the ratings API returns a result for an entity that wasn't requested
        THEN that result is dropped and the other results are still returned.
        """
        spgi_ratings = self.expected_spgi_ratings_response.model_dump(mode="json")
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/issuer_ratings/").respond(
            json={"results": {"21719": spgi_ratings, "99999": spgi_ratings}, "errors": {}}
        )

        resp = await get_issuer_ratings_from_identifiers(
            identifiers=["SPGI", "non-existent-company"],
            httpx_client=httpx_client,
        )

        assert list(resp.results) == ["SPGI"]
        assert resp.results["SPGI"].data == self.expected_spgi_ratings_response

    @pytest.mark.asyncio
    async def test_all_identifiers_fail_resolution(
        self,
        httpx_client: httpx2.AsyncClient,
        httpx2_mock,
    ) -> None:
        """
        WHEN all identifiers fail resolution
        THEN we get back an empty results dict and errors.
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/resolve_entities/").respond(
            json={
                "data": {
                    "non-existent-company": {
                        "error": "No identification triple found for the provided identifier: NON-EXISTENT-COMPANY of type: ticker"
                    }
                }
            }
        )

        expected_resp = GetIssuerRatingsFromIdentifiersResp.create(
            identifier_results={},
            identifier_info={},
            errors=[
                "non-existent-company: No identification triple found for the provided identifier: NON-EXISTENT-COMPANY of type: ticker"
            ],
        )

        resp = await get_issuer_ratings_from_identifiers(
            identifiers=["non-existent-company"],
            httpx_client=httpx_client,
        )

        assert resp == expected_resp

    @pytest.mark.asyncio
    async def test_fetch_security_ratings_from_identifiers(
        self, httpx_client: httpx2.AsyncClient, add_security_ratings_mock_resp: None
    ) -> None:
        """
        WHEN we request security ratings (using security_id)
        THEN we get back the security's ratings.
        """

        resp = await fetch_security_ratings_from_identifiers(
            security_ids=["123456789"],
            httpx_client=httpx_client,
        )

        expected_ratings = SecurityRatings(
            ciq_security_id=123456789,
            ratings={
                "FCLONG": RatingTypeData(
                    source="S&P Global",
                    latest=RatingDetail(
                        rating="AA+",
                        rating_datetime=datetime(2013, 4, 23, 16, 35, 10, tzinfo=timezone.utc),
                        rating_action_word="New Rating",
                        credit_watch=None,
                        credit_watch_datetime=None,
                        outlook="Stable",
                        outlook_datetime=datetime(2013, 4, 23, 16, 35, 10, tzinfo=timezone.utc),
                    ),
                    history=[],
                )
            },
        )

        assert resp.results["123456789"] == expected_ratings
        assert resp.errors == {}

    @pytest.mark.asyncio
    async def test_get_security_ratings_from_identifiers(
        self,
        httpx_client: httpx2.AsyncClient,
        httpx2_mock,
    ) -> None:
        """
        WHEN we request ratings for a security and a non-existent identifier
        THEN we get back the security's ratings and an error for the non-existent identifier.
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/security_ratings/").respond(
            json={
                "results": {
                    "123456789": {
                        "ciq_security_id": 123456789,
                        "ratings": {
                            "FCLONG": {
                                "latest": {
                                    "rating": "AA+",
                                    "rating_datetime": "2013-04-23T16:35:10Z",
                                    "rating_action_word": "New Rating",
                                    "credit_watch": None,
                                    "credit_watch_datetime": None,
                                    "outlook": "Stable",
                                    "outlook_datetime": "2013-04-23T16:35:10Z",
                                },
                                "history": [],
                                "source": "S&P Global",
                            }
                        },
                    }
                },
                "errors": {"invalid-id": "No ratings found for identifier invalid-id"},
            }
        )

        expected_ratings = SecurityRatings(
            ciq_security_id=123456789,
            ratings={
                "FCLONG": RatingTypeData(
                    source="S&P Global",
                    latest=RatingDetail(
                        rating="AA+",
                        rating_datetime=datetime(2013, 4, 23, 16, 35, 10, tzinfo=timezone.utc),
                        rating_action_word="New Rating",
                        credit_watch=None,
                        credit_watch_datetime=None,
                        outlook="Stable",
                        outlook_datetime=datetime(2013, 4, 23, 16, 35, 10, tzinfo=timezone.utc),
                    ),
                    history=[],
                )
            },
        )

        expected_resp = GetSecurityRatingsFromIdentifiersResp(
            results={"123456789": expected_ratings},
            errors=["invalid-id: No ratings found for identifier invalid-id"],
        )

        resp = await get_security_ratings_from_identifiers(
            security_ids=["123456789", "invalid-id"],
            httpx_client=httpx_client,
        )

        assert resp == expected_resp


@pytest.fixture
def add_spgi_revenue_sources_mock_resp(httpx2_mock) -> None:
    """Add mock response for SPGI revenue sources."""
    httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/revenue_sources/").respond(
        json={
            "results": {
                "21719": {
                    "revenue_sources": [
                        {"revenue_source_id": 1001, "revenue_source_name": "General Obligation"},
                        {"revenue_source_id": 1002, "revenue_source_name": "Water Revenue"},
                    ]
                }
            },
            "errors": {},
        }
    )


class TestRevenueSources:
    expected_spgi_revenue_sources = RevenueSources(
        revenue_sources=[
            RevenueSource(revenue_source_id=1001, revenue_source_name="General Obligation"),
            RevenueSource(revenue_source_id=1002, revenue_source_name="Water Revenue"),
        ]
    )

    @pytest.mark.asyncio
    async def test_fetch_revenue_sources_from_identifiers(
        self, httpx_client: httpx2.AsyncClient, add_spgi_revenue_sources_mock_resp: None
    ) -> None:
        """
        WHEN we request SPGI's revenue sources (using entity_id)
        THEN we get back SPGI's revenue sources.
        """

        resp = await fetch_revenue_sources_from_identifiers(
            entity_ids=[21719],
            httpx_client=httpx_client,
        )

        assert resp.results["21719"] == self.expected_spgi_revenue_sources
        assert resp.errors == {}

    @pytest.mark.asyncio
    async def test_get_revenue_sources_from_identifiers(
        self,
        httpx_client: httpx2.AsyncClient,
        add_spgi_resolve_entities_mock_resp: None,
        add_spgi_revenue_sources_mock_resp: None,
    ) -> None:
        """
        WHEN we request revenue sources for SPGI and a non-existent identifier
        THEN we get back SPGI's revenue sources and an error for the non-existent identifier.
        """

        expected_resp = GetRevenueSourcesFromIdentifiersResp.create(
            identifier_results={"SPGI": self.expected_spgi_revenue_sources},
            identifier_info={"SPGI": SPGI_ENTITY_INFO},
            errors=[
                "non-existent-company: No identification triple found for the provided identifier: NON-EXISTENT-COMPANY of type: ticker"
            ],
        )

        resp = await get_revenue_sources_from_identifiers(
            identifiers=["SPGI", "non-existent-company"],
            httpx_client=httpx_client,
        )

        assert resp == expected_resp

    @pytest.mark.asyncio
    async def test_get_revenue_sources_with_api_error(
        self,
        httpx_client: httpx2.AsyncClient,
        httpx2_mock,
    ) -> None:
        """
        WHEN the revenue sources API returns an error
        THEN the error keeps the API's message and identifies what the original identifier
            resolved to.
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/resolve_entities/").respond(
            json={
                "data": {
                    "USA": {
                        "entity_id": 4217533,
                        "entity_name": "United States",
                        "ticker": None,
                        "country": "USA",
                    }
                }
            }
        )
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/revenue_sources/").respond(
            json={"results": {}, "errors": {"4217533": "No results found."}}
        )

        expected_resp = GetRevenueSourcesFromIdentifiersResp.create(
            identifier_results={},
            identifier_info={},
            errors=["USA (resolved to United States, entity ID 4217533): No results found."],
        )

        resp = await get_revenue_sources_from_identifiers(
            identifiers=["USA"],
            httpx_client=httpx_client,
        )

        assert resp == expected_resp

    @pytest.mark.asyncio
    async def test_fetch_securities_from_revenue_source_ids(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN we request the securities for a revenue source
        THEN we get back the revenue source's CIQ security ids.
        """
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/revenue_source_securities/"
        ).respond(json={"results": {"1001": {"securities": [123456789, 987654321]}}, "errors": {}})

        resp = await fetch_securities_from_revenue_source_ids(
            revenue_source_ids=[1001],
            httpx_client=httpx_client,
        )

        assert resp.results["1001"] == RevenueSourceSecurities(securities=[123456789, 987654321])
        assert resp.errors == {}

    @pytest.mark.asyncio
    async def test_get_securities_from_revenue_source_ids(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN we request securities for a valid and an invalid revenue source id
        THEN we get back the valid revenue source's securities and an error for the invalid one.
        """
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/revenue_source_securities/"
        ).respond(
            json={
                "results": {"1001": {"securities": [123456789]}},
                "errors": {"9999": "No securities found for revenue source 9999"},
            }
        )

        expected_resp = GetSecuritiesFromRevenueSourceIdsResp(
            results={"1001": RevenueSourceSecurities(securities=[123456789])},
            errors=["9999: No securities found for revenue source 9999"],
        )

        resp = await get_securities_from_revenue_source_ids(
            revenue_source_ids=[1001, 9999],
            httpx_client=httpx_client,
        )

        assert resp == expected_resp

    @pytest.mark.parametrize(
        "revenue_source_ids",
        [
            pytest.param(1001, id="bare int"),
            pytest.param("1001", id="bare string"),
            pytest.param("[1001]", id="stringified json list"),
            pytest.param(["1001"], id="list of strings"),
        ],
    )
    def test_revenue_source_ids_coercion(self, revenue_source_ids) -> None:
        """
        WHEN revenue_source_ids are passed as a bare value, a JSON string, or a list of strings
        THEN they are coerced into a list of ints.
        """
        args = GetSecuritiesFromRevenueSourceIdsArgs(revenue_source_ids=revenue_source_ids)
        assert args.revenue_source_ids == [1001]


class TestGetSecurityRatingsFromIdentifiersArgs:
    def test_accepts_the_security_identifier_limit(self) -> None:
        security_identifiers = [f"S{i}" for i in range(RATINGS_MAX_SECURITY_IDENTIFIERS)]
        args = GetSecurityRatingsFromIdentifiersArgs(security_identifiers=security_identifiers)
        assert args.security_identifiers == security_identifiers

    def test_rejects_more_than_the_security_identifier_limit(self) -> None:
        with pytest.raises(
            ValidationError, match=f"at most {RATINGS_MAX_SECURITY_IDENTIFIERS} items"
        ):
            GetSecurityRatingsFromIdentifiersArgs(
                security_identifiers=[f"S{i}" for i in range(RATINGS_MAX_SECURITY_IDENTIFIERS + 1)]
            )


class TestGetSecuritiesFromRevenueSourceIdsArgs:
    def test_accepts_the_revenue_source_id_limit(self) -> None:
        revenue_source_ids = list(range(RATINGS_MAX_REVENUE_SOURCE_IDS))
        args = GetSecuritiesFromRevenueSourceIdsArgs(revenue_source_ids=revenue_source_ids)
        assert args.revenue_source_ids == revenue_source_ids

    def test_rejects_more_than_the_revenue_source_id_limit(self) -> None:
        with pytest.raises(
            ValidationError, match=f"at most {RATINGS_MAX_REVENUE_SOURCE_IDS} items"
        ):
            GetSecuritiesFromRevenueSourceIdsArgs(
                revenue_source_ids=list(range(RATINGS_MAX_REVENUE_SOURCE_IDS + 1))
            )
