from datetime import datetime, timezone

import httpx2
import pytest

from kfinance.domains.ratings.ratings_models import (
    EntityIdResp,
    EntityInfo,
    IssuerRatings,
    IssuerRatingTypeData,
    RatingDetail,
    RatingsAlternative,
    RatingTypeData,
    SecurityRatings,
)
from kfinance.domains.ratings.ratings_tools import (
    GetIssuerRatingsFromIdentifiersResp,
    GetSecurityRatingsFromIdentifiersResp,
    fetch_issuer_ratings_from_identifiers,
    fetch_security_ratings_from_identifiers,
    get_issuer_ratings_from_identifiers,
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


# Real dev responses (2026-12-09) from a server with the "not rated" decision: "Wawa" is not
# rated (the ratings index's closest company is Wawanesa), and two rated records share the name
# "Wawanesa Mutual Insurance Company".
WAWA_MESSAGE = (
    "No S&P-rated entity confidently matches 'Wawa'. The closest rated entity is "
    "Wawanesa Mutual Insurance Company; it may not be the same company."
)
WAWANESA = "Wawanesa Mutual Insurance Company"
WAWANESA_MESSAGE = f"More than one S&P-rated entity matches '{WAWANESA}'."
WAWANESA_US = {"company_id": 138358602, "company_name": WAWANESA, "rating_level": "issuer",
               "city": "San Diego", "state": "California", "country": "USA", "parent": None}  # fmt: skip
WAWANESA_CA = {"company_id": 4204662, "company_name": WAWANESA, "rating_level": "issuer",
               "city": "Winnipeg", "state": "Manitoba", "country": "CAN", "parent": None}  # fmt: skip
WAWA_INC = {"company_id": 854792, "company_name": "Wawa, Inc.", "rating_level": "none",
            "city": "Wawa", "state": "Pennsylvania", "country": "USA", "parent": None}  # fmt: skip
RESOLVE_WITH_RESOLUTION = {
    "data": {
        "Wawa": {"error": WAWA_MESSAGE},
        WAWANESA: {"error": WAWANESA_MESSAGE},
    },
    "resolution": {
        "Wawa": {
            "identifier_status": "no_confident_rated_match",
            "message": WAWA_MESSAGE,
            "alternatives": [WAWANESA_US, WAWA_INC],
        },
        WAWANESA: {
            "identifier_status": "multiple_rated_matches",
            "message": WAWANESA_MESSAGE,
            "alternatives": [WAWANESA_US, WAWANESA_CA],
        },
    },
}


def with_c_prefix(alternative: dict) -> dict:
    return {**alternative, "company_id": f"C_{alternative['company_id']}"}


class TestNameResolution:
    """resolve_entities' `resolution` (from servers with the "not rated" decision) reaches the LLM."""

    def test_entity_id_resp_keeps_resolution(self) -> None:
        resp = EntityIdResp.model_validate(RESOLVE_WITH_RESOLUTION)
        assert resp.errors == {"Wawa": WAWA_MESSAGE, WAWANESA: WAWANESA_MESSAGE}
        assert resp.resolution["Wawa"].identifier_status == "no_confident_rated_match"
        assert [a.company_id for a in resp.resolution[WAWANESA].alternatives] == [
            138358602,
            4204662,
        ]

    def test_entity_id_resp_without_resolution(self) -> None:
        """Servers without the decision send only `data`."""
        resp = EntityIdResp.model_validate({"data": {"SPGI": SPGI_ENTITY_INFO.model_dump()}})
        assert resp.identifiers_resolved == {"SPGI": SPGI_ENTITY_INFO}
        assert resp.resolution == {}

    def test_alternatives_serialize_with_c_prefix(self) -> None:
        alternative = RatingsAlternative.model_validate(WAWANESA_US)
        assert alternative.model_dump(mode="json") == with_c_prefix(WAWANESA_US)

    @pytest.mark.asyncio
    async def test_not_rated_and_shared_names_reach_the_llm(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN "Wawa" is not rated and two rated companies share the name "Wawanesa Mutual Insurance Company"
        THEN both come back as errors with the server's wording, with their resolution and C_ ids,
        and a note says to ask which Wawanesa is meant and use its C_ id.
        """
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/resolve_entities/").respond(
            json=RESOLVE_WITH_RESOLUTION
        )
        resp = await get_issuer_ratings_from_identifiers(
            identifiers=["Wawa", WAWANESA], httpx_client=httpx_client
        )
        assert resp.model_dump(mode="json") == {
            "results": {},
            "resolution": {
                "Wawa": {
                    "identifier_status": "no_confident_rated_match",
                    "message": WAWA_MESSAGE,
                    "alternatives": [with_c_prefix(WAWANESA_US), with_c_prefix(WAWA_INC)],
                },
                WAWANESA: {
                    "identifier_status": "multiple_rated_matches",
                    "message": WAWANESA_MESSAGE,
                    "alternatives": [with_c_prefix(WAWANESA_US), with_c_prefix(WAWANESA_CA)],
                },
            },
            "notes": [
                f"More than one company is named '{WAWANESA}'. Ask the user which one they mean, then use "
                'its C_ id from alternatives as the identifier from now on, e.g. identifiers=["C_4204662"] '
                "for the one in Winnipeg, Manitoba."
            ],
            "errors": [f"Wawa: {WAWA_MESSAGE}", f"{WAWANESA}: {WAWANESA_MESSAGE}"],
        }

    @pytest.mark.asyncio
    async def test_an_answer_rated_only_through_securities_keeps_its_resolution(
        self, httpx_client: httpx2.AsyncClient, httpx2_mock
    ) -> None:
        """
        WHEN the server answers with a company S&P rates only through its securities
        THEN the issuer ratings call's "No results found." comes with the resolution saying why.
        """
        message = f"S&P rates only the securities of {WAWANESA}, not the company itself, so it has no issuer ratings."
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/resolve_entities/").respond(
            json={
                "data": {
                    "Wawanesa": {
                        "entity_id": 138358602,
                        "entity_name": WAWANESA,
                        "ticker": None,
                        "country": "USA",
                    }
                },  # fmt: skip
                "resolution": {
                    "Wawanesa": {
                        "identifier_status": "answer",
                        "message": message,
                        "alternatives": [{**WAWANESA_US, "rating_level": "securities_only"}],
                    }
                },  # fmt: skip
            }
        )
        httpx2_mock.post("https://kfinance.kensho.com/api/v1/ratings/issuer_ratings/").respond(
            json={"results": {}, "errors": {"138358602": "No results found."}}
        )
        resp = await get_issuer_ratings_from_identifiers(
            identifiers=["Wawanesa"], httpx_client=httpx_client
        )
        body = resp.model_dump(mode="json")
        assert body["resolution"]["Wawanesa"]["message"] == message
        assert (
            body["resolution"]["Wawanesa"]["alternatives"][0]["rating_level"] == "securities_only"
        )
        assert "notes" not in body
        assert body["errors"] == [
            f"Wawanesa (resolved to {WAWANESA}, entity ID 138358602): No results found."
        ]

    @pytest.mark.asyncio
    async def test_responses_without_resolution_are_unchanged(
        self,
        httpx_client: httpx2.AsyncClient,
        add_spgi_resolve_entities_mock_resp: None,
        add_spgi_ratings_mock_resp: None,
    ) -> None:
        resp = await get_issuer_ratings_from_identifiers(
            identifiers=["SPGI", "non-existent-company"], httpx_client=httpx_client
        )
        assert list(resp.model_dump(mode="json")) == ["results", "errors"]
