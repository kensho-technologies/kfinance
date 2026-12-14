import asyncio
import contextlib
from contextlib import nullcontext as does_not_raise
from dataclasses import dataclass
from datetime import datetime
import json
from typing import Any

from pydantic import BaseModel, ValidationError
import pytest
from respx import Router

from kfinance.client.kfinance import Client
from kfinance.conftest import SPGI_COMPANY_ID, SPGI_ID_TRIPLE, SPGI_TICKER
from kfinance.domains.companies.company_models import (
    COMPANY_ID_PREFIX,
    IdentificationTripleWithCompanyInfo,
)
from kfinance.domains.companies.company_tools import (
    GetInfoFromIdentifiers,
    GetInfoFromIdentifiersResp,
)
from kfinance.domains.line_items.line_item_tools_snl import (
    GetSnlBankRegFinancialLineItemFromIdentifiers,
)
from kfinance.domains.relationships.relationship_models import RelationshipType
from kfinance.domains.relationships.relationship_tools import (
    GetRelationshipFromIdentifiers,
    GetRelationshipFromIdentifiersArgs,
)
from kfinance.integrations.tool_calling.all_tools import ALL_TOOLS
from kfinance.integrations.tool_calling.tool_calling_models import (
    DEFAULT_MAX_IDENTIFIERS,
    IdentifierInfoWithResult,
    KfinanceTool,
    ToolArgsWithIdentifiers,
    ToolRespWithIdInfoAndErrors,
    ValidQuarter,
)


class TestIdentifiersCoercion:
    """LLMs sometimes pass identifiers as a bare string or a stringified JSON list."""

    @pytest.mark.parametrize(
        "input_val, expected",
        [
            pytest.param(["IBM", "AAPL"], ["IBM", "AAPL"], id="normal list unchanged"),
            pytest.param("IBM", ["IBM"], id="bare string wrapped in list"),
            pytest.param('["IBM", "AAPL"]', ["IBM", "AAPL"], id="stringified list parsed"),
            pytest.param('["IBM"]', ["IBM"], id="stringified single-element list"),
            pytest.param(" IBM ", ["IBM"], id="bare string stripped"),
            pytest.param("[not json", ["[not json"], id="malformed bracket string treated as bare"),
        ],
    )
    def test_coerce_identifiers(self, input_val: Any, expected: list[str]) -> None:
        result = ToolArgsWithIdentifiers.model_validate({"identifiers": input_val})
        assert result.identifiers == expected

    def test_empty_string_raises(self) -> None:
        """min_length=1 still enforced after coercion wraps bare string."""
        # A bare empty string becomes [""] which has length 1 — that's fine.
        # But an empty list should still fail.
        with pytest.raises(ValidationError):
            ToolArgsWithIdentifiers.model_validate({"identifiers": "[]"})


# ponytail: the SNL tool is listed explicitly until it is registered in ALL_TOOLS.
TOOLS_WITH_IDENTIFIERS = [
    tool_cls
    for tool_cls in [*ALL_TOOLS, GetSnlBankRegFinancialLineItemFromIdentifiers]
    if "identifiers" in tool_cls.model_fields["args_schema"].default.model_fields
]


class TestIdentifiersLimit:
    def test_accepts_the_default_maximum(self) -> None:
        identifiers = [f"C_{i}" for i in range(DEFAULT_MAX_IDENTIFIERS)]
        args = ToolArgsWithIdentifiers.model_validate({"identifiers": identifiers})
        assert args.identifiers == identifiers

    def test_rejects_more_than_the_default_maximum(self) -> None:
        identifiers = [f"C_{i}" for i in range(DEFAULT_MAX_IDENTIFIERS + 1)]
        with pytest.raises(ValidationError, match=f"at most {DEFAULT_MAX_IDENTIFIERS} items"):
            ToolArgsWithIdentifiers.model_validate({"identifiers": identifiers})

    def test_limit_applies_after_stringified_list_coercion(self) -> None:
        identifiers = json.dumps([f"C_{i}" for i in range(DEFAULT_MAX_IDENTIFIERS + 1)])
        with pytest.raises(ValidationError, match=f"at most {DEFAULT_MAX_IDENTIFIERS} items"):
            ToolArgsWithIdentifiers.model_validate({"identifiers": identifiers})

    @pytest.mark.parametrize("tool_cls", TOOLS_WITH_IDENTIFIERS, ids=lambda t: t.__name__)
    def test_every_tool_schema_limits_identifiers(self, tool_cls: type[KfinanceTool]) -> None:
        """A tool that redefines `identifiers` must keep a limit no higher than the default."""
        args_schema = tool_cls.model_fields["args_schema"].default
        max_items = args_schema.model_json_schema()["properties"]["identifiers"].get("maxItems")
        assert max_items is not None
        assert max_items <= DEFAULT_MAX_IDENTIFIERS


class TestGetEndpointsFromToolCallsWithGrounding:
    @pytest.mark.asyncio
    async def test_get_info_from_identifier_with_grounding(
        self, mock_client: Client, httpx2_mock: Router
    ) -> None:
        """
        GIVEN a KfinanceTool tool
        WHEN we run the tool with `run_with_grounding`
        THEN we get back endpoint urls in addition to the usual tool response.
        """

        # truncated from the original
        resp_data = {
            "name": "S&P Global Inc.",
            "status": "Operating",
            "company_id": f"{COMPANY_ID_PREFIX}{SPGI_COMPANY_ID}",
            "ticker": SPGI_TICKER,
        }
        resp_endpoint = [
            "https://kfinance.kensho.com/api/v1/ids",
            "https://kfinance.kensho.com/api/v1/info/21719",
        ]
        expected_resp = {
            "data": GetInfoFromIdentifiersResp(results={"SPGI": resp_data}),
            "endpoint_urls": resp_endpoint,
        }
        del resp_data["company_id"]
        del resp_data["ticker"]

        # Mock the /ids endpoint
        httpx2_mock.post(
            "https://kfinance.kensho.com/api/v1/ids", json={"identifiers": ["SPGI"]}
        ).respond(json={"data": {"SPGI": SPGI_ID_TRIPLE.model_dump(mode="json")}})

        # Mock the /info endpoint
        httpx2_mock.get(f"https://kfinance.kensho.com/api/v1/info/{SPGI_COMPANY_ID}").respond(
            json=resp_data
        )

        tool = GetInfoFromIdentifiers(kfinance_client=mock_client)
        resp = await tool.run_with_endpoint_tracking(identifiers=["SPGI"])
        assert resp == expected_resp


class TestValidQuarter:
    class QuarterModel(BaseModel):
        quarter: ValidQuarter | None

    @pytest.mark.parametrize(
        "input_quarter, expectation, expected_quarter",
        [
            pytest.param(1, does_not_raise(), "1", id="int input coerced to str"),
            pytest.param("1", does_not_raise(), "1", id="str input stays str"),
            pytest.param(None, does_not_raise(), None, id="None input works"),
            pytest.param(5, pytest.raises(ValidationError), None, id="invalid int raises"),
            pytest.param("5", pytest.raises(ValidationError), None, id="invalid str raises"),
            pytest.param(0, pytest.raises(ValidationError), None, id="zero raises"),
            pytest.param("abc", pytest.raises(ValidationError), None, id="non-digit str raises"),
        ],
    )
    def test_valid_quarter(
        self,
        input_quarter: int | str | None,
        expectation: contextlib.AbstractContextManager,
        expected_quarter: str | None,
    ) -> None:
        """
        GIVEN a model that uses `ValidQuarter`
        WHEN we deserialize with int, str, or None
        THEN valid inputs are converted as str. Invalid values raise.
        """
        with expectation:
            res = self.QuarterModel.model_validate(dict(quarter=input_quarter))
            assert res.quarter == expected_quarter

    @pytest.mark.parametrize("input_quarter", [1, 2, 3, 4, "1", "2", "3", "4"])
    def test_model_dump_outputs_string(self, input_quarter: int | str) -> None:
        """Ensure model_dump() outputs is always string."""
        res = self.QuarterModel.model_validate(dict(quarter=input_quarter))
        dumped = res.model_dump()
        assert isinstance(dumped["quarter"], str)


class TestRunSyncAndAsync:
    def test_run_sync_and_async(self, add_spgi_supplier_mock_resp: None, httpx_client: Any) -> None:
        """
        GIVEN a sync environment with sync and async clients (via asyncio.run)
        WHEN requests are made with both sync and async clients in a sync
        THEN all calls return the same results without erroring out.
        """

        args = GetRelationshipFromIdentifiersArgs(
            identifiers=["SPGI"],
            relationship_type=RelationshipType.supplier,
        )

        sync_client = Client(refresh_token="foo")
        # Set access token so that the client doesn't try to fetch it.
        sync_client.kfinance_api_client._access_token = "foo"  # noqa: SLF001
        sync_client.kfinance_api_client._access_token_expiry = int(datetime(2100, 1, 1).timestamp())  # noqa: SLF001
        async_client = Client(refresh_token="foo")
        async_client.kfinance_api_client._access_token = "foo"  # noqa: SLF001
        async_client.kfinance_api_client._access_token_expiry = int(  # noqa: SLF001
            datetime(2100, 1, 1).timestamp()
        )

        def run_sync() -> Any:
            tool = GetRelationshipFromIdentifiers(kfinance_client=sync_client)
            sync_resp = tool.run(args.model_dump(mode="json"))
            return sync_resp

        async def run_async_twice() -> Any:
            tool = GetRelationshipFromIdentifiers(kfinance_client=async_client)
            async_resp1 = await tool.ainvoke(args.model_dump(mode="json"))
            async_resp2 = await tool.ainvoke(args.model_dump(mode="json"))
            return async_resp1, async_resp2

        # Sync calls can be run multiple times (no async loop issues)
        sync_res1 = run_sync()
        sync_res2 = run_sync()

        # Event loop gets closed after asyncio.run, so we run the tool twice in the function
        async_res1, async_res2 = asyncio.run(run_async_twice())

        # Sync calls can still be run after async calls
        sync_res3 = run_sync()
        sync_res4 = run_sync()

        assert sync_res1 == sync_res2 == sync_res3 == sync_res4 == async_res1 == async_res2


@dataclass
class ToolRespTestParams:
    identifier_results: dict[str, int]
    identifier_errors: dict[str, list[str]]
    identifier_info: dict[str, IdentificationTripleWithCompanyInfo]
    expected_results: dict[str, IdentifierInfoWithResult[int]]
    expected_errors: list[str]


class TestToolResp:
    @pytest.mark.parametrize(
        "params",
        [
            pytest.param(
                ToolRespTestParams(
                    identifier_results={},
                    identifier_errors={},
                    identifier_info={},
                    expected_results={},
                    expected_errors=[],
                ),
                id="no ids",
            ),
            pytest.param(
                ToolRespTestParams(
                    identifier_results={},
                    identifier_errors={},
                    identifier_info={
                        "COMP": IdentificationTripleWithCompanyInfo(
                            company_id=10,
                            security_id=None,
                            trading_item_id=None,
                            company_name="Company",
                            ticker=None,
                            country=None,
                        )
                    },
                    expected_results={},
                    expected_errors=[],
                ),
                id="no id results, but some identifier info. there should still be no output results.",
            ),
            pytest.param(
                ToolRespTestParams(
                    identifier_results={"COMP": 5, "OTHER": 7},
                    identifier_errors={},
                    identifier_info={
                        "COMP": IdentificationTripleWithCompanyInfo(
                            company_id=10,
                            security_id=None,
                            trading_item_id=None,
                            company_name="Company",
                            ticker=None,
                            country=None,
                        ),
                        "OTHER": IdentificationTripleWithCompanyInfo(
                            company_id=20,
                            security_id=1,
                            trading_item_id=1,
                            company_name="Other Company",
                            ticker="EX:OTH",
                            country="SWE",
                        ),
                    },
                    expected_results={
                        "COMP": IdentifierInfoWithResult(
                            company_name="Company", ticker=None, country=None, data=5
                        ),
                        "OTHER": IdentifierInfoWithResult(
                            company_name="Other Company", ticker="EX:OTH", country="SWE", data=7
                        ),
                    },
                    expected_errors=[],
                ),
                id="multiple id results. no errors",
            ),
            pytest.param(
                ToolRespTestParams(
                    identifier_results={},
                    identifier_errors={
                        "COMP": ["some error about comp"],
                        "OTHER": ["error 1 about other", "error 2 about other"],
                    },
                    identifier_info={
                        "OTHER": IdentificationTripleWithCompanyInfo(
                            company_id=20,
                            security_id=1,
                            trading_item_id=1,
                            company_name="Other Company",
                            ticker="EX:OTH",
                            country="SWE",
                        )
                    },
                    expected_results={},
                    expected_errors=[
                        "(identifier: COMP): some error about comp",
                        "(identifier: OTHER; company: Other Company; ticker: EX:OTH; country: SWE): error 1 about other",
                        "(identifier: OTHER; company: Other Company; ticker: EX:OTH; country: SWE): error 2 about other",
                    ],
                ),
                id="multiple id errors. one of them has no id info. no results.",
            ),
            pytest.param(
                ToolRespTestParams(
                    identifier_results={"COMP": 3},
                    identifier_errors={"OTHER": ["error about other"]},
                    identifier_info={
                        "COMP": IdentificationTripleWithCompanyInfo(
                            company_id=10,
                            security_id=None,
                            trading_item_id=None,
                            company_name="Company",
                            ticker=None,
                            country=None,
                        ),
                        "OTHER": IdentificationTripleWithCompanyInfo(
                            company_id=20,
                            security_id=1,
                            trading_item_id=1,
                            company_name="Other Company",
                            ticker=None,
                            country="SWE",
                        ),
                    },
                    expected_results={
                        "COMP": IdentifierInfoWithResult(
                            company_name="Company", ticker=None, country=None, data=3
                        ),
                    },
                    expected_errors=[
                        "(identifier: OTHER; company: Other Company; country: SWE): error about other"
                    ],
                ),
                id="one id result and one id error.",
            ),
        ],
    )
    def test_tool_resp_with_id_info(self, params: ToolRespTestParams) -> None:
        tool_resp = ToolRespWithIdInfoAndErrors[int](
            identifier_results=params.identifier_results,
            identifier_info=params.identifier_info,
            identifier_errors=params.identifier_errors,
        )
        assert params.expected_results == tool_resp.results
        assert params.expected_errors == tool_resp.errors
