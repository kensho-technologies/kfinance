from datetime import datetime, timezone
import json

import httpx2
from pydantic import ValidationError
import pytest

from kfinance.domains.ratings.ratings_models import (
    EntityInfo,
    IssuerRatings,
    IssuerRatingsResp,
    IssuerRatingTypeData,
    RatingDetail,
    RatingTypeData,
    RevenueSource,
    RevenueSources,
    RevenueSourceSecurities,
    RevenueSourceSecuritiesResp,
    RevenueSourceSecuritiesWithRatingsSummary,
    RevenueSourcesResp,
    SecurityRatings,
    SecurityRatingsResp,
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


def security_ratings_json(security_id: int, latest_ratings: dict[str, str | None]) -> dict:
    """Build a security ratings result with the given latest rating for each rating type."""
    return {
        "ciq_security_id": security_id,
        "ratings": {
            rating_type: {
                "latest": {"rating": rating, "rating_datetime": "2013-04-23T16:35:10Z"},
                "history": [],
                "source": "S&P Global",
            }
            for rating_type, rating in latest_ratings.items()
        },
    }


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
    async def test_blank_identifier_only_fails_itself(
        self,
        httpx_client: httpx2.AsyncClient,
        httpx2_mock,
        add_spgi_resolve_entities_mock_resp: None,
        add_spgi_ratings_mock_resp: None,
    ) -> None:
        """
        WHEN we request ratings for SPGI and a blank identifier
        THEN the blank identifier isn't sent to the API and gets its own error, and we still get
            back SPGI's ratings.
        """
        expected_resp = GetIssuerRatingsFromIdentifiersResp.create(
            identifier_results={"SPGI": self.expected_spgi_ratings_response},
            identifier_info={"SPGI": SPGI_ENTITY_INFO},
            errors=[
                '" ": The identifier is blank.',
                # The resolve_entities mock always returns this error.
                "non-existent-company: No identification triple found for the provided identifier: NON-EXISTENT-COMPANY of type: ticker",
            ],
        )

        resp = await get_issuer_ratings_from_identifiers(
            identifiers=["SPGI", " "],
            httpx_client=httpx_client,
        )

        assert resp == expected_resp
        assert json.loads(httpx2_mock.calls[0].request.content) == {"identifiers": ["SPGI"]}

    @pytest.mark.asyncio
    async def test_only_blank_identifiers_make_no_requests(
        self,
        httpx_client: httpx2.AsyncClient,
        httpx2_mock,
    ) -> None:
        """
        WHEN every identifier is blank
        THEN no request is made, and each identifier gets an error.
        """
        resp = await get_issuer_ratings_from_identifiers(
            identifiers=["", "  "],
            httpx_client=httpx_client,
        )

        assert resp.results == {}
        assert resp.errors == [
            '"": The identifier is blank.',
            '"  ": The identifier is blank.',
        ]
        assert len(httpx2_mock.calls) == 0

    @pytest.mark.asyncio
    async def test_blank_security_identifier_only_fails_itself(
        self,
        httpx_client: httpx2.AsyncClient,
        httpx2_mock,
        add_security_ratings_mock_resp: None,
    ) -> None:
        """
        WHEN we request security ratings for a security and a blank identifier
        THEN the blank identifier isn't sent to the API and gets its own error, and we still get
            back the security's ratings.
        """
        resp = await get_security_ratings_from_identifiers(
            security_ids=["123456789", ""],
            httpx_client=httpx_client,
        )

        assert list(resp.results) == ["123456789"]
        assert resp.errors == ['"": The identifier is blank.']
        assert json.loads(httpx2_mock.calls[0].request.content) == {"security_ids": ["123456789"]}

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
        THEN we get back the valid revenue source's securities with a summary of the ratings of
            those that have ratings, the number of securities without ratings, and an error for the
            invalid revenue source.
        """
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/revenue_source_securities/"
        ).respond(
            json={
                "results": {"1001": {"securities": [1, 2, 3, 4]}},
                "errors": {"9999": "No securities found for revenue source 9999"},
            }
        )
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/security_ratings/",
            json={"security_ids": ["1", "2", "3", "4"]},
        ).respond(
            json={
                "results": {
                    "1": security_ratings_json(1, {"FCLONG": "AA", "STDSHORT": "A-1+"}),
                    "2": security_ratings_json(2, {"FCLONG": "AA"}),
                    "3": security_ratings_json(3, {"FCLONG": None}),
                },
                "errors": {"4": "No ratings found for identifier 4"},
            }
        )

        expected_resp = GetSecuritiesFromRevenueSourceIdsResp(
            results={
                "1001": RevenueSourceSecuritiesWithRatingsSummary(
                    # Security 3 (no latest rating) counts as NR. Securities 2 and 3 have no
                    # STDSHORT ratings, so they aren't counted under it. Security 4 (no ratings)
                    # isn't counted.
                    ratings_summary={
                        "FCLONG": {"AA": 2, "NR": 1},
                        "STDSHORT": {"A-1+": 1},
                    },
                    security_count=4,
                    securities_in_summary=3,
                    securities=[1, 2, 3, 4],
                )
            },
            errors=["9999: No securities found for revenue source 9999"],
        )

        resp = await get_securities_from_revenue_source_ids(
            revenue_source_ids=[1001, 9999],
            httpx_client=httpx_client,
        )

        assert resp == expected_resp

    @pytest.mark.asyncio
    async def test_security_ratings_are_fetched_in_batches(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN revenue sources back more securities than one security ratings request accepts
        THEN each security's ratings are fetched once, RATINGS_MAX_SECURITY_IDENTIFIERS per request.
        """
        security_ids = list(range(1, RATINGS_MAX_SECURITY_IDENTIFIERS + 51))
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/revenue_source_securities/"
        ).respond(
            json={
                "results": {
                    "1001": {"securities": security_ids},
                    # Shares its securities with 1001, so they aren't fetched again.
                    "1002": {"securities": security_ids[:10]},
                },
                "errors": {},
            }
        )
        for batch in [
            security_ids[:RATINGS_MAX_SECURITY_IDENTIFIERS],
            security_ids[RATINGS_MAX_SECURITY_IDENTIFIERS:],
        ]:
            httpx2_mock.post(
                "https://kfinance.kensho.com/api/v1/ratings/security_ratings/",
                json={"security_ids": [str(security_id) for security_id in batch]},
            ).respond(
                json={
                    "results": {
                        str(security_id): security_ratings_json(security_id, {"FCLONG": "AA"})
                        for security_id in batch
                    },
                    "errors": {},
                }
            )

        resp = await get_securities_from_revenue_source_ids(
            revenue_source_ids=[1001, 1002],
            httpx_client=httpx_client,
        )

        assert len(httpx2_mock.calls) == 3
        assert resp.results["1001"].ratings_summary == {"FCLONG": {"AA": len(security_ids)}}
        assert resp.results["1002"].ratings_summary == {"FCLONG": {"AA": 10}}
        assert resp.results["1001"].securities_in_summary == len(security_ids)
        assert resp.errors == []

    @pytest.mark.asyncio
    async def test_securities_with_errors_are_left_out_of_the_summary(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN the security ratings endpoint returns errors for some securities
        THEN those securities are left out of the summary and securities_in_summary, without an
            error.
        """
        security_ids = [1, 2, 3, 4, 5, 6]
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/revenue_source_securities/"
        ).respond(json={"results": {"1001": {"securities": security_ids}}, "errors": {}})
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/security_ratings/",
            json={"security_ids": [str(security_id) for security_id in security_ids]},
        ).respond(
            json={
                "results": {"1": security_ratings_json(1, {"FCLONG": "AA"})},
                "errors": {
                    "2": "No ratings found for identifier 2",
                    "3": "No ratings found for identifier 3",
                    "4": "No ratings found for identifier 4",
                    "5": "You do not have permission to perform this action",
                    "6": "You do not have permission to perform this action",
                },
            }
        )

        resp = await get_securities_from_revenue_source_ids(
            revenue_source_ids=[1001],
            httpx_client=httpx_client,
        )

        assert resp.results["1001"].ratings_summary == {"FCLONG": {"AA": 1}}
        assert resp.results["1001"].securities_in_summary == 1
        assert resp.errors == []

    @pytest.mark.asyncio
    async def test_failed_security_ratings_batch_is_left_out_of_the_summary(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN a security ratings request fails
        THEN its securities are left out of the summary and securities_in_summary instead of
            counted as unrated, with an error.
        """
        security_ids = list(range(1, RATINGS_MAX_SECURITY_IDENTIFIERS + 3))
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/revenue_source_securities/"
        ).respond(json={"results": {"1001": {"securities": security_ids}}, "errors": {}})
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/security_ratings/",
            json={
                "security_ids": [
                    str(security_id)
                    for security_id in security_ids[:RATINGS_MAX_SECURITY_IDENTIFIERS]
                ]
            },
        ).respond(status_code=400, text="Bad request")
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/security_ratings/",
            json={
                "security_ids": [
                    str(security_id)
                    for security_id in security_ids[RATINGS_MAX_SECURITY_IDENTIFIERS:]
                ]
            },
        ).respond(
            json={
                "results": {
                    str(security_id): security_ratings_json(security_id, {"FCLONG": "BB"})
                    for security_id in security_ids[RATINGS_MAX_SECURITY_IDENTIFIERS:]
                },
                "errors": {},
            }
        )

        resp = await get_securities_from_revenue_source_ids(
            revenue_source_ids=[1001],
            httpx_client=httpx_client,
        )

        assert resp.results["1001"].ratings_summary == {"FCLONG": {"BB": 2}}
        assert resp.results["1001"].securities_in_summary == 2
        assert resp.results["1001"].securities == security_ids
        assert resp.errors == [
            f"The ratings of {RATINGS_MAX_SECURITY_IDENTIFIERS} securities couldn't be fetched, "
            "so they're left out of the summaries."
        ]

    @pytest.mark.parametrize(
        "failed_response",
        [
            pytest.param({"status_code": 503}, id="server error"),
            pytest.param({"text": "not json"}, id="invalid json"),
            pytest.param(
                # A rating type without its required source.
                {"json": {"results": {"1": {"ratings": {"FCLONG": {"latest": None}}}}}},
                id="invalid response",
            ),
        ],
    )
    @pytest.mark.asyncio
    async def test_failed_security_ratings_batch_only_fails_that_batch(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock, failed_response: dict
    ) -> None:
        """
        WHEN a security ratings request fails with a server error, or its response doesn't parse
        THEN only that batch's securities are left out of the summary, and the tool doesn't fail.
        """
        security_ids = list(range(1, RATINGS_MAX_SECURITY_IDENTIFIERS + 3))
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/revenue_source_securities/"
        ).respond(json={"results": {"1001": {"securities": security_ids}}, "errors": {}})
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/security_ratings/",
            json={
                "security_ids": [
                    str(security_id)
                    for security_id in security_ids[:RATINGS_MAX_SECURITY_IDENTIFIERS]
                ]
            },
        ).respond(**failed_response)
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/security_ratings/",
            json={
                "security_ids": [
                    str(security_id)
                    for security_id in security_ids[RATINGS_MAX_SECURITY_IDENTIFIERS:]
                ]
            },
        ).respond(
            json={
                "results": {
                    str(security_id): security_ratings_json(security_id, {"FCLONG": "BB"})
                    for security_id in security_ids[RATINGS_MAX_SECURITY_IDENTIFIERS:]
                },
                "errors": {},
            }
        )

        resp = await get_securities_from_revenue_source_ids(
            revenue_source_ids=[1001],
            httpx_client=httpx_client,
        )

        assert resp.results["1001"].ratings_summary == {"FCLONG": {"BB": 2}}
        assert resp.results["1001"].securities_in_summary == 2
        assert resp.errors == [
            f"The ratings of {RATINGS_MAX_SECURITY_IDENTIFIERS} securities couldn't be fetched, "
            "so they're left out of the summaries."
        ]

    @pytest.mark.asyncio
    async def test_rating_type_without_a_latest_rating_counts_as_unrated(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN a security's rating type has no latest rating (latest is null)
        THEN the ratings still parse, and the security counts as NR under that type.
        """
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/revenue_source_securities/"
        ).respond(json={"results": {"1001": {"securities": [1, 2]}}, "errors": {}})
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/security_ratings/").respond(
            json={
                "results": {
                    "1": security_ratings_json(1, {"FCLONG": "AA"}),
                    "2": {
                        "ciq_security_id": 2,
                        "ratings": {
                            "FCLONG": {
                                "latest": None,
                                "history": [
                                    {"rating": "A", "rating_datetime": "2013-04-23T16:35:10Z"}
                                ],
                                "source": "S&P Global",
                            }
                        },
                    },
                },
                "errors": {},
            }
        )

        resp = await get_securities_from_revenue_source_ids(
            revenue_source_ids=[1001],
            httpx_client=httpx_client,
        )

        assert resp.results["1001"].ratings_summary == {"FCLONG": {"AA": 1, "NR": 1}}
        assert resp.results["1001"].securities_in_summary == 2

    @pytest.mark.asyncio
    async def test_securities_listed_more_than_once_are_counted_once(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN a revenue source lists a security more than once
        THEN the security is counted and returned once.
        """
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/revenue_source_securities/"
        ).respond(json={"results": {"1001": {"securities": [1, 1, 2, 2]}}, "errors": {}})
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ratings/security_ratings/",
            json={"security_ids": ["1", "2"]},
        ).respond(
            json={
                "results": {"1": security_ratings_json(1, {"FCLONG": "AA"})},
                "errors": {"2": "No ratings found for identifier 2"},
            }
        )

        resp = await get_securities_from_revenue_source_ids(
            revenue_source_ids=[1001],
            httpx_client=httpx_client,
        )

        assert resp.results["1001"].ratings_summary == {"FCLONG": {"AA": 1}}
        assert resp.results["1001"].security_count == 2
        assert resp.results["1001"].securities_in_summary == 1
        assert resp.results["1001"].securities == [1, 2]

    @pytest.mark.parametrize(
        "revenue_source_ids",
        [
            pytest.param(1001, id="bare int"),
            pytest.param("1001", id="bare string"),
            pytest.param("[1001]", id="stringified json list"),
            pytest.param(["1001"], id="list of strings"),
            pytest.param(1001.0, id="bare whole float"),
        ],
    )
    def test_revenue_source_ids_coercion(self, revenue_source_ids) -> None:
        """
        WHEN revenue_source_ids are passed as a bare value, a JSON string, or a list of strings
        THEN they are coerced into a list of ints.
        """
        args = GetSecuritiesFromRevenueSourceIdsArgs(revenue_source_ids=revenue_source_ids)
        assert args.revenue_source_ids == [1001]

    @pytest.mark.parametrize(
        "revenue_source_ids",
        [pytest.param(None, id="none"), pytest.param({"id": 1001}, id="dict")],
    )
    def test_invalid_revenue_source_ids_raise_a_validation_error(self, revenue_source_ids) -> None:
        """
        WHEN revenue_source_ids can't be coerced into a list
        THEN validation fails with a ValidationError instead of a TypeError.
        """
        with pytest.raises(ValidationError):
            GetSecuritiesFromRevenueSourceIdsArgs(revenue_source_ids=revenue_source_ids)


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


@pytest.mark.parametrize(
    "resp_model",
    [IssuerRatingsResp, RevenueSourcesResp, SecurityRatingsResp, RevenueSourceSecuritiesResp],
)
def test_errors_only_response_has_empty_results(resp_model) -> None:
    """
    WHEN every requested entity errors and the API leaves out results
    THEN the response still validates, with empty results.
    """
    resp = resp_model.model_validate({"errors": {"21719": "Not found"}})

    assert resp.results == {}
    assert resp.errors == {"21719": "Not found"}
