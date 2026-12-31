import copy
from datetime import date, datetime, timezone
from io import BytesIO
import re
from typing import Optional
from unittest import TestCase

import numpy as np
import pandas as pd
from PIL.Image import open as image_open
import time_machine

from kfinance.client.kfinance import (
    Company,
    Earnings,
    ParticipantInMerger,
    Relationships,
    Security,
    Ticker,
    TradingItem,
    Transcript,
)
from kfinance.client.models.response_models import PostResponse, SingleResultResp
from kfinance.domains.capitalizations.capitalization_models import Capitalizations
from kfinance.domains.companies.company_models import IdentificationTriple
from kfinance.domains.earnings.earning_models import EarningsCallResp
from kfinance.domains.estimates.estimates_models import (
    AnalystRecommendations,
    AnalystRecommendationsItem,
    CiqEstimates,
    ConsensusTargetPrice,
    ConsensusTargetPriceItem,
)
from kfinance.domains.key_developments.key_devs_models import KeyDevEventType, KeyDevsResp
from kfinance.domains.line_items.line_item_models import LineItemResp
from kfinance.domains.mergers_and_acquisitions.merger_and_acquisition_models import (
    MergerInfo,
    MergersInfo,
    MergersResp,
)
from kfinance.domains.prices.price_models import HistoryMetadataResp
from kfinance.domains.relationships.relationship_models import (
    RelatedCompany,
    RelationshipResponse,
    RelationshipType,
)
from kfinance.domains.segments.segment_models import SegmentsResp
from kfinance.domains.statements.statement_models import StatementsResp


msft_company_id = 21835
msft_security_id = 2630412
msft_isin = "US5949181045"
msft_cusip = "594918104"
msft_trading_item_id = 2630413
msft_buys_mongo = "517414"


MOCK_TRADING_ITEM_DB = {
    msft_trading_item_id: {
        "metadata": HistoryMetadataResp.model_validate(
            {
                "currency": "USD",
                "symbol": "MSFT",
                "exchange_name": "NasdaqGS",
                "instrument_type": "Equity",
                "first_trade_date": "1986-03-13",
            }
        ),
        "price_chart": {
            "2020-01-01": {
                "2021-01-01": b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03"
            }
        },
    }
}


MOCK_COMPANY_DB = {
    msft_company_id: {
        "info": {
            "name": "Microsoft Corporation",
            "status": "Operating",
            "type": "Public Company",
            "simple_industry": "Software",
            "number_of_employees": "228000.0000",
            "founding_date": "1975-01-01",
            "webpage": "www.microsoft.com",
            "address": "One Microsoft Way",
            "city": "Redmond",
            "zip_code": "98052-6399",
            "state": "Washington",
            "country": "United States",
            "iso_country": "USA",
        },
        "earnings_call_dates": {"earnings": ["2004-07-22T21:30:00"]},
        "earnings": EarningsCallResp.model_validate(
            {
                "earnings": [
                    {
                        "name": "Microsoft Corporation, Q4 2024 Earnings Call, Jul 25, 2024",
                        "key_dev_id": 1916266380,
                        "datetime": "2024-07-25T21:30:00Z",
                    },
                    {
                        "name": "Microsoft Corporation, Q1 2025 Earnings Call, Oct 24, 2024",
                        "key_dev_id": 1916266381,
                        "datetime": "2024-10-24T21:30:00Z",
                    },
                    {
                        "name": "Microsoft Corporation, Q2 2025 Earnings Call, Jan 25, 2025",
                        "key_dev_id": 1916266382,
                        "datetime": "2025-01-25T21:30:00Z",
                    },
                ]
            }
        ),
        "estimates": CiqEstimates.model_validate(
            {
                "estimate_type": "consensus",
                "period_type": "quarterly",
                "periods": {
                    "FY2025Q4": {
                        "period_end_date": "2025-12-31",
                        "estimates": [
                            {
                                "name": "Revenue Consensus High",
                                "value": "3955000000.000000",
                                "ticker_or_company": "Company Level",
                                "currency": "USD",
                            },
                            {
                                "name": "Revenue Consensus Low",
                                "value": "3806400000.000000",
                                "ticker_or_company": "Company Level",
                                "currency": "USD",
                            },
                            {
                                "name": "Revenue Consensus Mean",
                                "value": "3881725460.000000",
                                "ticker_or_company": "Company Level",
                                "currency": "USD",
                            },
                            {
                                "name": "Revenue Consensus Median",
                                "value": "3883000000.000000",
                                "ticker_or_company": "Company Level",
                                "currency": "USD",
                            },
                        ],
                    }
                },
            }
        ),
        "consensus_target_price": ConsensusTargetPrice(
            currency="USD",
            effective_date="2025-06-01",
            estimates=[
                ConsensusTargetPriceItem(name="Target Price Consensus High", value="600.000000"),
                ConsensusTargetPriceItem(name="Target Price Consensus Low", value="400.000000"),
                ConsensusTargetPriceItem(name="Target Price Consensus Mean", value="520.000000"),
                ConsensusTargetPriceItem(name="Target Price Consensus Median", value="525.000000"),
            ],
        ),
        "analyst_recommendations": AnalystRecommendations(
            effective_date="2025-06-01",
            estimates=[
                AnalystRecommendationsItem(name="# of Analyst Recommendations - Buy", value="12"),
                AnalystRecommendationsItem(name="# of Analyst Recommendations - Hold", value="5"),
                AnalystRecommendationsItem(name="# of Analyst Recommendations - Sell", value="1"),
            ],
        ),
        "key_devs": KeyDevsResp.model_validate(
            {
                "results": {
                    "M&A Calls": [
                        {
                            "key_dev_id": 1001,
                            "situation": "Microsoft held a call about its acquisition",
                            "announced_date_utc": "2024-05-01T12:00:00Z",
                            "most_important_date_utc": "2024-05-02T12:00:00Z",
                            "source": "Company Website",
                            "company_role": "Target",
                            "has_transcript": True,
                        },
                        {
                            "key_dev_id": 1002,
                            "situation": "Microsoft held a second call about the acquisition",
                            "announced_date_utc": "2024-06-01T12:00:00Z",
                            "most_important_date_utc": "2024-06-02T12:00:00Z",
                            "source": "Company Website",
                            "company_role": "Target",
                            "has_transcript": False,
                        },
                    ],
                    "Client Announcements": [
                        {
                            "key_dev_id": 1003,
                            "situation": "Microsoft announced a new client",
                            "announced_date_utc": "2024-07-01T12:00:00Z",
                            "most_important_date_utc": "2024-07-01T12:00:00Z",
                            "source": "Press Release",
                            "company_role": "Subject",
                        }
                    ],
                },
                "next_time_band": None,
            }
        ),
        "line_items": {
            "revenue": LineItemResp.model_validate(
                {
                    "currency": "USD",
                    "periods": {
                        "CY2019": {
                            "period_end_date": "2019-12-31",
                            "num_months": 12,
                            "line_item": {
                                "name": "Revenue",
                                "value": "125843000000.000000",
                                "sources": [],
                            },
                        },
                        "CY2020": {
                            "period_end_date": "2020-12-31",
                            "num_months": 12,
                            "line_item": {
                                "name": "Revenue",
                                "value": "143015000000.000000",
                                "sources": [],
                            },
                        },
                        "CY2021": {
                            "period_end_date": "2021-12-31",
                            "num_months": 12,
                            "line_item": {
                                "name": "Revenue",
                                "value": "168088000000.000000",
                                "sources": [],
                            },
                        },
                        "CY2022": {
                            "period_end_date": "2022-12-31",
                            "num_months": 12,
                            "line_item": {
                                "name": "Revenue",
                                "value": "198270000000.000000",
                                "sources": [],
                            },
                        },
                        "CY2023": {
                            "period_end_date": "2023-12-31",
                            "num_months": 12,
                            "line_item": {
                                "name": "Revenue",
                                "value": "211915000000.000000",
                                "sources": [],
                            },
                        },
                    },
                }
            )
        },
        "segments": SegmentsResp.model_validate(
            {
                "currency": "USD",
                "periods": {
                    "CY2024": {
                        "period_end_date": "2024-12-31",
                        "num_months": 12,
                        "segments": [
                            {
                                "name": "Intelligent Cloud",
                                "line_items": [
                                    {
                                        "name": "Operating Income",
                                        "value": 49584000000.0,
                                        "sources": [],
                                    },
                                    {"name": "Revenue", "value": 105362000000.0, "sources": []},
                                ],
                            },
                            {
                                "name": "More Personal Computing",
                                "line_items": [
                                    {
                                        "name": "Operating Income",
                                        "value": 19309000000.0,
                                        "sources": [],
                                    },
                                    {"name": "Revenue", "value": 62032000000.0, "sources": []},
                                ],
                            },
                            {
                                "name": "Productivity and Business Processes",
                                "line_items": [
                                    {
                                        "name": "Operating Income",
                                        "value": 40540000000.0,
                                        "sources": [],
                                    },
                                    {"name": "Revenue", "value": 77728000000.0, "sources": []},
                                ],
                            },
                        ],
                    }
                },
            }
        ),
        "advisors": {
            msft_buys_mongo: {
                "advisors": [
                    {
                        "advisor_company_id": 251994106,
                        "advisor_company_name": "Kensho Technologies, Inc.",
                        "advisor_type_name": "Professional Mongo Enjoyer",
                    }
                ]
            }
        },
        RelationshipType.supplier: RelationshipResponse(
            current=[RelatedCompany(company_name="foo", company_id=883103)],
            previous=[
                RelatedCompany(company_name="bar", company_id=472898),
                RelatedCompany(company_name="baz", company_id=8182358),
            ],
        ),
        # sponsored_fund comes from the Company Relationships dataset, so it also has
        # pending and cancelled relationships.
        RelationshipType.sponsored_fund: RelationshipResponse(
            current=[RelatedCompany(company_name="foo", company_id=883103)],
            previous=[RelatedCompany(company_name="bar", company_id=472898)],
            pending=[RelatedCompany(company_name="baz", company_id=8182358)],
            cancelled=[RelatedCompany(company_name="qux", company_id=251994106)],
        ),
    },
    31696: {"info": {"name": "MongoMusic, Inc."}},
    18805: {"info": {"name": "Angel Investors L.P."}},
    20087: {"info": {"name": "Draper Richards, L.P."}},
    22103: {"info": {"name": "BRV Partners, LLC"}},
    23745: {"info": {"name": "Venture Frogs, LLC"}},
    105902: {"info": {"name": "ARGUS Capital International Limited"}},
    880300: {"info": {"name": "Sony Music Entertainment, Inc."}},
}

MOCK_TRANSCRIPT_DB = {
    1916266380: {
        "transcript": [
            {
                "component_type": "Presentation Operator Message",
                "person_name": "Operator",
                "text": "Good morning, and welcome to Microsoft's Fourth Quarter 2024 Earnings Conference Call.",
            },
            {
                "component_type": "Presenter Speech",
                "person_name": "Satya Nadella",
                "text": "Thank you for joining us today. We had an exceptional quarter with strong growth across all segments.",
            },
        ]
    },
    1916266381: {
        "transcript": [
            {
                "component_type": "Presentation Operator Message",
                "person_name": "Operator",
                "text": "Good morning, and welcome to Microsoft's First Quarter 2025 Earnings Conference Call.",
            }
        ]
    },
}

INCOME_STATEMENT = StatementsResp.model_validate(
    {
        "currency": "USD",
        "periods": {
            "CY2019": {
                "period_end_date": "2019-12-31",
                "num_months": 12,
                "statements": [
                    {
                        "name": "Income Statement",
                        "line_items": [
                            {"name": "Revenues", "value": "125843000000.000000", "sources": []},
                            {
                                "name": "Total Revenues",
                                "value": "125843000000.000000",
                                "sources": [],
                            },
                        ],
                    }
                ],
            }
        },
    }
)

MERGERS_RESP = MergersResp.model_validate(
    {
        "target": [
            {
                "transaction_id": 0,
                "status": "Closed",
                "start_date": "2021-01-01",
                "closed_date": "2021-01-01",
                "target": "Microsoft Corporation",
                "buyers": [],
            },
        ],
        "buyer": [
            {
                "transaction_id": 517414,
                "status": "Closed",
                "start_date": "2000-09-12",
                "closed_date": "2000-09-12",
                "target": "MongoMusic, Inc.",
                "buyers": ["Microsoft Corporation"],
            },
            {
                "transaction_id": 596722,
                "status": "Closed",
                "start_date": "2000-12-05",
                "closed_date": "2000-12-05",
                "target": "Digital Anvil, Inc.",
                "buyers": ["Microsoft Corporation"],
            },
        ],
        "seller": [
            {
                "transaction_id": 455551,
                "status": "Closed",
                "start_date": "2000-01-30",
                "closed_date": "2000-03-17",
                "target": "VacationSpot.com, Inc.",
                "buyers": ["Expedia, Inc."],
            },
            {
                "transaction_id": 456045,
                "status": "Closed",
                "start_date": "2000-02-15",
                "closed_date": "2000-09-05",
                "target": "TransPoint, LLC",
                "buyers": ["CheckFree Corp."],
            },
        ],
    }
)

MOCK_SECURITY_DB = {msft_security_id: {"isin": msft_isin, "cusip": msft_cusip}}

msft_id_triple = IdentificationTriple(
    company_id=msft_company_id, security_id=msft_security_id, trading_item_id=msft_trading_item_id
)

MOCK_TICKER_DB = {"MSFT": msft_id_triple.model_dump(mode="json")}

MOCK_ISIN_DB = {msft_isin: msft_id_triple.model_dump(mode="json")}

MOCK_CUSIP_DB = {msft_cusip: msft_id_triple.model_dump(mode="json")}

MOCK_MERGERS_DB = {
    msft_buys_mongo: MergerInfo.model_validate(
        {
            "timeline": [
                {"status": "Announced", "date": "2000-09-12"},
                {"status": "Closed", "date": "2000-09-12"},
            ],
            "participants": {
                "target": {
                    "company_id": 31696,
                    "company_name": "MongoMusic, Inc.",
                    "percent_ownership": None,
                    "advisors": None,
                },
                "buyers": [
                    {
                        "company_id": 21835,
                        "company_name": "Microsoft Corporation",
                        "percent_ownership": "100.00",
                        "advisors": None,
                    }
                ],
                "sellers": [
                    {
                        "company_id": 18805,
                        "company_name": "Angel Investors L.P.",
                        "percent_ownership": None,
                        "advisors": None,
                    },
                    {
                        "company_id": 20087,
                        "company_name": "Draper Richards, L.P.",
                        "percent_ownership": None,
                        "advisors": None,
                    },
                    {
                        "company_id": 22103,
                        "company_name": "BRV Partners, LLC",
                        "percent_ownership": None,
                        "advisors": None,
                    },
                    {
                        "company_id": 23745,
                        "company_name": "Venture Frogs, LLC",
                        "percent_ownership": None,
                        "advisors": None,
                    },
                    {
                        "company_id": 105902,
                        "company_name": "ARGUS Capital International Limited",
                        "percent_ownership": None,
                        "advisors": None,
                    },
                    {
                        "company_id": 880300,
                        "company_name": "Sony Music Entertainment, Inc.",
                        "percent_ownership": None,
                        "advisors": None,
                    },
                ],
            },
            "consideration": {
                "currency_name": "US Dollar",
                "current_calculated_gross_total_transaction_value": "51609375.000000",
                "current_calculated_implied_equity_value": "51609375.000000",
                "current_calculated_implied_enterprise_value": "51609375.000000",
                "presentation_gross_total_transaction_value": "51609375.000000",
                "presentation_implied_equity_value": "51609375.000000",
                "presentation_implied_enterprise_value": "51609375.000000",
                "target_stock_premium_1_day_prior": None,
                "target_stock_premium_7_days_prior": None,
                "target_stock_premium_30_days_prior": None,
                "current_calculated_tev_ebit": None,
                "current_calculated_tev_ebitda": None,
                "current_calculated_tev_revenues": None,
                "current_calculated_equity_net_income": None,
                "presentation_tev_ebit": None,
                "presentation_tev_ebitda": None,
                "presentation_tev_revenues": None,
                "presentation_equity_net_income": None,
                "details": [
                    {
                        "scenario": "Stock Lump Sum",
                        "subtype": "Common Equity",
                        "cash_or_cash_equivalent_per_target_share_unit": None,
                        "number_of_target_shares_sought": "1000000.000000",
                        "current_calculated_gross_value_of_consideration": "51609375.000000",
                    }
                ],
            },
            "details": {
                "buy_side_termination_fee": None,
                "sell_side_termination_fee": None,
                "comment": "Microsoft Corp. (Nasdaq: MSFT) acquired MongoMusic Inc. for approximately $51.6 million in stock on October 12, 2000.",
            },
        }
    )
}


def ordered(obj):
    if isinstance(obj, dict):
        return sorted((k, ordered(v)) for k, v in obj.items())
    if isinstance(obj, list):
        return sorted(ordered(x) for x in obj)
    else:
        return obj


class MockKFinanceApiClient:
    def __init__(self):
        """Create a mock kfinance api client"""
        pass

    def fetch_id_triple(self, identifier: int | str, exchange_code: Optional[str] = None) -> dict:
        """Get the ID triple from ticker."""
        if re.match("^[a-zA-Z]{2}[a-zA-Z0-9]{9}[0-9]{1}$", str(identifier)):
            return MOCK_ISIN_DB[identifier]
        elif re.match("^[a-zA-Z0-9]{9}$", str(identifier)):
            return MOCK_CUSIP_DB[identifier]
        else:
            return MOCK_TICKER_DB[identifier]

    def fetch_isin(self, security_id: int) -> dict:
        """Get the ISIN."""
        return {"isin": MOCK_SECURITY_DB[security_id]["isin"]}

    def fetch_cusip(self, security_id: int) -> dict:
        """Get the CUSIP."""
        return {"cusip": MOCK_SECURITY_DB[security_id]["cusip"]}

    def fetch_history_metadata(self, trading_item_id):
        """Get history metadata"""
        return MOCK_TRADING_ITEM_DB[trading_item_id]["metadata"].model_copy()

    def fetch_price_chart(
        self, trading_item_id, is_adjusted, start_date, end_date, periodicity
    ) -> bytes:
        """Get price chart"""
        return MOCK_TRADING_ITEM_DB[trading_item_id]["price_chart"][start_date][end_date]

    def fetch_info(self, company_id: int) -> dict:
        """Get info"""
        return MOCK_COMPANY_DB[company_id]["info"]

    def fetch_earnings_dates(self, company_id: int):
        """Get the earnings dates"""
        return MOCK_COMPANY_DB[company_id]["earnings_call_dates"]

    def fetch_statement(
        self,
        company_ids,
        statement_type,
        period_type,
        start_year,
        end_year,
        start_quarter,
        end_quarter,
    ):
        """Get a statement"""
        return PostResponse[StatementsResp](
            results={str(company_ids[0]): INCOME_STATEMENT}, errors={}
        )

    def fetch_estimates(
        self,
        estimate_type,
        company_id,
        start_year,
        end_year,
        start_quarter,
        end_quarter,
        num_periods_forward,
        num_periods_backward,
        period_type,
    ):
        estimates = MOCK_COMPANY_DB[company_id]["estimates"]
        return SingleResultResp[CiqEstimates](result=estimates)

    def fetch_consensus_target_price(self, company_id):
        """Get consensus target price estimates"""
        consensus_target_price = MOCK_COMPANY_DB[company_id]["consensus_target_price"]
        return SingleResultResp[ConsensusTargetPrice](result=consensus_target_price)

    def fetch_analyst_recommendations(self, company_id):
        """Get analyst recommendations"""
        analyst_recommendations = MOCK_COMPANY_DB[company_id]["analyst_recommendations"]
        return SingleResultResp[AnalystRecommendations](result=analyst_recommendations)

    def fetch_key_devs(
        self,
        company_id,
        start_date=None,
        end_date=None,
        key_dev_category=None,
        event_type=None,
        transcripts_only=False,
    ):
        """Get key developments"""
        return MOCK_COMPANY_DB[company_id]["key_devs"]

    def fetch_line_item(
        self,
        company_ids,
        line_item,
        period_type,
        start_year,
        end_year,
        start_quarter,
        end_quarter,
        calendar_type=None,
        num_periods=None,
        num_periods_back=None,
    ):
        """Get a statement"""
        line_item_resp = MOCK_COMPANY_DB[company_ids[0]]["line_items"][line_item]
        return PostResponse[LineItemResp](results={str(company_ids[0]): line_item_resp}, errors={})

    def fetch_market_caps_tevs_and_shares_outstanding(
        self,
        company_id: int,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> Capitalizations:
        return Capitalizations.model_validate(
            {
                "currency": "USD",
                "market_caps": [
                    {
                        "date": "2025-01-01",
                        "market_cap": "3133802247084.000000",
                        "tev": "3152211247084.000000",
                        "shares_outstanding": 7434880776,
                    },
                    {
                        "date": "2025-01-02",
                        "market_cap": "3112092395218.000000",
                        "tev": "3130501395218.000000",
                        "shares_outstanding": 7434880776,
                    },
                ],
            }
        )

    def fetch_segments(
        self,
        company_ids,
        segment_type,
        period_type,
        start_year,
        end_year,
        start_quarter,
        end_quarter,
    ):
        """Get a segment"""
        return PostResponse[SegmentsResp](
            results={str(company_ids[0]): MOCK_COMPANY_DB[company_ids[0]]["segments"]}, errors={}
        )

    def fetch_companies_from_relationship(
        self, company_id: int, relationship_type: RelationshipType
    ) -> RelationshipResponse:
        return MOCK_COMPANY_DB[company_id][relationship_type]

    def fetch_earnings(self, company_id: int) -> dict:
        """Get the earnings for a company."""
        return MOCK_COMPANY_DB[company_id]["earnings"]

    def fetch_transcript(self, key_dev_id: int) -> dict:
        """Get the transcript for an earnings item."""
        return MOCK_TRANSCRIPT_DB[key_dev_id]

    def fetch_mergers_for_company(self, company_id: int) -> MergersResp:
        return copy.deepcopy(MERGERS_RESP)

    def fetch_mergers_info(
        self, transaction_ids: list[int], include_advisors: bool = False
    ) -> MergersInfo:
        return MergersInfo.model_validate(
            {
                "results": {
                    transaction_id: info
                    for transaction_id, info in MOCK_MERGERS_DB.items()
                    if transaction_id in transaction_ids
                }
            }
        )

    def fetch_advisors_for_company_in_merger(self, transaction_id, advised_company_id):
        return copy.deepcopy(MOCK_COMPANY_DB[advised_company_id]["advisors"][transaction_id])


class TestTradingItem(TestCase):
    def setUp(self):
        """setup tests"""
        self.kfinance_api_client = MockKFinanceApiClient()
        self.msft_trading_item_from_id = TradingItem(
            self.kfinance_api_client, int(msft_trading_item_id)
        )
        self.msft_trading_item_from_ticker = TradingItem.from_ticker(
            self.kfinance_api_client, "MSFT"
        )

    def test_trading_item_id(self) -> None:
        """test trading item id"""
        expected_trading_item_id = int(msft_trading_item_id)
        trading_item_id = self.msft_trading_item_from_id.trading_item_id
        self.assertEqual(expected_trading_item_id, trading_item_id)

        trading_item_id = self.msft_trading_item_from_ticker.trading_item_id
        self.assertEqual(expected_trading_item_id, trading_item_id)

    def test_history_metadata(self) -> None:
        """test history metadata"""
        expected_history_metadata: HistoryMetadataResp = MOCK_TRADING_ITEM_DB[msft_trading_item_id][
            "metadata"
        ].model_copy()
        history_metadata = self.msft_trading_item_from_id.history_metadata
        assert history_metadata == expected_history_metadata

    def test_price_chart(self):
        """test price chart"""
        expected_price_chart = image_open(
            BytesIO(
                MOCK_TRADING_ITEM_DB[msft_trading_item_id]["price_chart"]["2020-01-01"][
                    "2021-01-01"
                ]
            )
        )
        price_chart = self.msft_trading_item_from_id.price_chart(
            start_date="2020-01-01", end_date="2021-01-01"
        )
        self.assertEqual(expected_price_chart, price_chart)

        price_chart = self.msft_trading_item_from_ticker.price_chart(
            start_date="2020-01-01", end_date="2021-01-01"
        )
        self.assertEqual(expected_price_chart, price_chart)


class TestCompany(TestCase):
    def setUp(self):
        """setup tests"""
        self.kfinance_api_client = MockKFinanceApiClient()
        self.msft_company = ParticipantInMerger(
            kfinance_api_client=self.kfinance_api_client,
            transaction_id=msft_buys_mongo,
            company=Company(
                kfinance_api_client=self.kfinance_api_client,
                company_id=msft_company_id,
            ),
        )

    def test_company_id(self) -> None:
        """test company id"""
        expected_company_id = msft_company_id
        company_id = self.msft_company.company.company_id
        self.assertEqual(expected_company_id, company_id)

    def test_info(self) -> None:
        """test info"""
        expected_info = MOCK_COMPANY_DB[msft_company_id]["info"]
        info = self.msft_company.company.info
        self.assertEqual(expected_info, info)

    def test_name(self) -> None:
        """test name"""
        expected_name = MOCK_COMPANY_DB[msft_company_id]["info"]["name"]
        name = self.msft_company.company.name
        self.assertEqual(expected_name, name)

    def test_founding_date(self) -> None:
        """test founding date"""
        expected_founding_date = datetime.strptime(
            MOCK_COMPANY_DB[msft_company_id]["info"]["founding_date"], "%Y-%m-%d"
        ).date()
        founding_date = self.msft_company.company.founding_date
        self.assertEqual(expected_founding_date, founding_date)

    def test_earnings_call_datetimes(self) -> None:
        """test earnings call datetimes"""
        expected_earnings_call_datetimes = [
            datetime.fromisoformat(
                MOCK_COMPANY_DB[msft_company_id]["earnings_call_dates"]["earnings"][0]
            ).replace(tzinfo=timezone.utc)
        ]
        earnings_call_datetimes = self.msft_company.company.earnings_call_datetimes
        self.assertEqual(expected_earnings_call_datetimes, earnings_call_datetimes)

    def test_income_statement(self) -> None:
        """test income statement"""
        # Extract statements data from the periods structure
        periods_data = INCOME_STATEMENT.model_dump(mode="json")["periods"]
        statements_data = {}
        for period_key, period_data in periods_data.items():
            period_statements = {}
            for statement in period_data["statements"]:
                for line_item in statement["line_items"]:
                    period_statements[line_item["name"]] = line_item["value"]
            statements_data[period_key] = period_statements

        expected_income_statement = (
            pd.DataFrame(statements_data).apply(pd.to_numeric).replace(np.nan, None)
        )

        income_statement = self.msft_company.company.income_statement()
        pd.testing.assert_frame_equal(expected_income_statement, income_statement)

    def test_estimate(self) -> None:
        estimates: CiqEstimates = MOCK_COMPANY_DB[msft_company_id]["estimates"]

        estimates_data = {}
        for period_key, period_data in estimates.periods.items():
            period_estimates = {}
            for ticker_or_company, group in period_data.estimates.items():
                for estimate in group.estimates:
                    period_estimates[(ticker_or_company, estimate.name)] = estimate.value
            estimates_data[period_key] = period_estimates

        expected_estimate = pd.DataFrame(estimates_data).apply(pd.to_numeric).replace(np.nan, None)
        expected_estimate.index = pd.MultiIndex.from_tuples(
            expected_estimate.index, names=["ticker_or_company", "name"]
        )
        estimate = self.msft_company.company.consensus_estimates()
        pd.testing.assert_frame_equal(expected_estimate, estimate)

    def test_consensus_target_price(self) -> None:
        """test consensus target price"""
        target_price: ConsensusTargetPrice = MOCK_COMPANY_DB[msft_company_id][
            "consensus_target_price"
        ]

        data = {estimate.name: estimate.value for estimate in target_price.estimates}
        expected_df = pd.DataFrame([data])
        expected_df.insert(0, "effective_date", target_price.effective_date)
        expected_df.insert(1, "currency", target_price.currency)

        result = self.msft_company.company.consensus_target_price()
        pd.testing.assert_frame_equal(expected_df, result)

    def test_analyst_recommendations(self) -> None:
        """test analyst recommendations"""
        analyst_recs: AnalystRecommendations = MOCK_COMPANY_DB[msft_company_id][
            "analyst_recommendations"
        ]

        data = {estimate.name: estimate.value for estimate in analyst_recs.estimates}
        expected_df = pd.DataFrame([data])
        expected_df.insert(0, "effective_date", analyst_recs.effective_date)

        result = self.msft_company.company.analyst_recommendations()
        pd.testing.assert_frame_equal(expected_df, result)

    def test_key_developments(self) -> None:
        """test key developments, including the has_transcript column"""
        key_devs: KeyDevsResp = MOCK_COMPANY_DB[msft_company_id]["key_devs"]
        events = [
            (category, event) for category, events in key_devs.results.items() for event in events
        ]
        has_transcript = [True, False, False]

        expected_df = pd.DataFrame(
            [
                {
                    "category": category,
                    **event.model_dump(exclude={"has_transcript"}),
                    "has_transcript": expected_has_transcript,
                }
                for (category, event), expected_has_transcript in zip(events, has_transcript)
            ]
        )

        result = self.msft_company.company.key_developments(
            event_type=KeyDevEventType.MNA_CALL, transcripts_only=True
        )
        pd.testing.assert_frame_equal(expected_df, result)

    def test_revenue(self) -> None:
        """test revenue"""
        line_item_response: LineItemResp = MOCK_COMPANY_DB[msft_company_id]["line_items"]["revenue"]

        line_item_data = {}
        for period_key, period_data in line_item_response.periods.items():
            line_item_data[period_key] = period_data.line_item.value

        expected_revenue = (
            pd.DataFrame({"line_item": line_item_data})
            .transpose()
            .apply(pd.to_numeric)
            .replace(np.nan, None)
            .set_index(pd.Index(["revenue"]))
        )
        revenue = self.msft_company.company.revenue()
        pd.testing.assert_frame_equal(expected_revenue, revenue)

    def test_business_segments(self) -> None:
        """test business statement"""
        expected_segments = MOCK_COMPANY_DB[msft_company_id]["segments"].model_dump(mode="json")[
            "periods"
        ]

        business_segment = self.msft_company.company.business_segments()
        self.assertEqual(expected_segments, business_segment)

    def test_relationships(self) -> None:
        """
        WHEN we fetch the relationships of a company
        THEN we get back a Relationships object.
        """

        expected_suppliers = MOCK_COMPANY_DB[msft_company_id][RelationshipType.supplier]

        suppliers_via_method = self.msft_company.company.relationships(RelationshipType.supplier)
        self.assertIsInstance(suppliers_via_method, Relationships)
        # Company ids should match
        self.assertEqual(
            sorted([c.company_id for c in suppliers_via_method.current]),
            sorted([c.company_id for c in expected_suppliers.current]),
        )
        self.assertEqual(
            sorted([c.company_id for c in suppliers_via_method.previous]),
            sorted([c.company_id for c in expected_suppliers.previous]),
        )
        # The api omits pending and cancelled for Business Relationships types.
        self.assertEqual(list(suppliers_via_method.pending), [])
        self.assertEqual(list(suppliers_via_method.cancelled), [])

        # Fetching via property should return the same result
        suppliers_via_property = self.msft_company.company.supplier
        self.assertEqual(suppliers_via_property, suppliers_via_method)

    def test_relationships_with_cr_only_statuses(self) -> None:
        """
        WHEN we fetch a Company Relationships-only relationship type
        THEN the pending and cancelled companies are populated too.
        """

        expected = MOCK_COMPANY_DB[msft_company_id][RelationshipType.sponsored_fund]

        sponsored_funds = self.msft_company.company.relationships(RelationshipType.sponsored_fund)
        self.assertEqual(
            sorted([c.company_id for c in sponsored_funds.pending]),
            sorted([c.company_id for c in expected.pending]),
        )
        self.assertEqual(
            sorted([c.company_id for c in sponsored_funds.cancelled]),
            sorted([c.company_id for c in expected.cancelled]),
        )

        # Fetching via property should return the same result
        self.assertEqual(self.msft_company.company.sponsored_fund, sponsored_funds)

    def test_mergers(self) -> None:
        expected_mergers = MERGERS_RESP.model_dump(mode="json")
        mergers = self.msft_company.company.mergers_and_acquisitions
        mergers_json = {
            "target": [
                {
                    "transaction_id": merger.transaction_id,
                    "status": merger.status,
                    "start_date": merger.start_date,
                    "closed_date": merger.closed_date,
                    "target": merger.target,
                    "buyers": merger.buyers,
                }
                for merger in mergers["target"]
            ],
            "buyer": [
                {
                    "transaction_id": merger.transaction_id,
                    "status": merger.status,
                    "start_date": merger.start_date,
                    "closed_date": merger.closed_date,
                    "target": merger.target,
                    "buyers": merger.buyers,
                }
                for merger in mergers["buyer"]
            ],
            "seller": [
                {
                    "transaction_id": merger.transaction_id,
                    "status": merger.status,
                    "start_date": merger.start_date,
                    "closed_date": merger.closed_date,
                    "target": merger.target,
                    "buyers": merger.buyers,
                }
                for merger in mergers["seller"]
            ],
        }
        self.assertEqual(ordered(expected_mergers), ordered(mergers_json))

    def test_advisors(self) -> None:
        expected_advisors_json = MOCK_COMPANY_DB[msft_company_id]["advisors"][msft_buys_mongo][
            "advisors"
        ]
        expected_company_ids: list[int] = []
        expected_advisor_type_names: list[str] = []
        for advisor in expected_advisors_json:
            expected_company_ids.append(int(advisor["advisor_company_id"]))
            expected_advisor_type_names.append(str(advisor["advisor_type_name"]))
        advisors = self.msft_company.advisors
        company_ids: list[int] = []
        advisor_type_names: list[str] = []
        for advisor in advisors:
            company_ids.append(advisor.company.company_id)
            advisor_type_names.append(advisor.advisor_type_name)
        self.assertListEqual(expected_company_ids, company_ids)
        self.assertListEqual(expected_advisor_type_names, advisor_type_names)


class TestSecurity(TestCase):
    def setUp(self):
        """setup tests"""
        self.kfinance_api_client = MockKFinanceApiClient()
        self.msft_security = Security(self.kfinance_api_client, msft_security_id)

    def test_security_id(self) -> None:
        """test security id"""
        expected_security_id = msft_security_id
        security_id = self.msft_security.security_id
        self.assertEqual(expected_security_id, security_id)

    def test_isin(self) -> None:
        """test isin"""
        expected_isin = MOCK_SECURITY_DB[self.msft_security.security_id]["isin"]
        isin = self.msft_security.isin
        self.assertEqual(expected_isin, isin)


class TestTicker(TestCase):
    def setUp(self):
        """setup tests"""
        self.kfinance_api_client = MockKFinanceApiClient()
        self.msft_ticker_from_ticker = Ticker(self.kfinance_api_client, "MSFT")
        self.msft_ticker_from_isin = Ticker(self.kfinance_api_client, msft_isin)
        self.msft_ticker_from_cusip = Ticker(self.kfinance_api_client, msft_cusip)
        self.msft_ticker_from_id_triple = Ticker(
            self.kfinance_api_client,
            company_id=msft_company_id,
            security_id=msft_security_id,
            trading_item_id=msft_trading_item_id,
        )

    def test_company_id(self) -> None:
        """test company id"""
        expected_company_id = MOCK_TICKER_DB[self.msft_ticker_from_ticker.ticker]["company_id"]
        company_id = self.msft_ticker_from_ticker.company_id
        self.assertEqual(expected_company_id, company_id)

        company_id = self.msft_ticker_from_isin.company_id
        self.assertEqual(expected_company_id, company_id)

        company_id = self.msft_ticker_from_cusip.company_id
        self.assertEqual(expected_company_id, company_id)

        company_id = self.msft_ticker_from_id_triple.company_id
        self.assertEqual(expected_company_id, company_id)

    def test_security_id(self) -> None:
        """test security id"""
        expected_security_id = MOCK_TICKER_DB[self.msft_ticker_from_ticker.ticker]["security_id"]
        security_id = self.msft_ticker_from_ticker.security_id
        self.assertEqual(expected_security_id, security_id)

        security_id = self.msft_ticker_from_isin.security_id
        self.assertEqual(expected_security_id, security_id)

        security_id = self.msft_ticker_from_cusip.security_id
        self.assertEqual(expected_security_id, security_id)

        security_id = self.msft_ticker_from_id_triple.security_id
        self.assertEqual(expected_security_id, security_id)

    def test_trading_item_id(self) -> None:
        """test trading item id"""
        expected_trading_item_id = MOCK_TICKER_DB[self.msft_ticker_from_ticker.ticker][
            "trading_item_id"
        ]
        trading_item_id = self.msft_ticker_from_ticker.trading_item_id
        self.assertEqual(expected_trading_item_id, trading_item_id)

        trading_item_id = self.msft_ticker_from_isin.trading_item_id
        self.assertEqual(expected_trading_item_id, trading_item_id)

        trading_item_id = self.msft_ticker_from_cusip.trading_item_id
        self.assertEqual(expected_trading_item_id, trading_item_id)

        trading_item_id = self.msft_ticker_from_id_triple.trading_item_id
        self.assertEqual(expected_trading_item_id, trading_item_id)

    def test_cusip(self) -> None:
        """test cusip"""
        expected_cusip = msft_cusip
        cusip = self.msft_ticker_from_ticker.cusip
        self.assertEqual(expected_cusip, cusip)

        cusip = self.msft_ticker_from_isin.cusip
        self.assertEqual(expected_cusip, cusip)

        cusip = self.msft_ticker_from_cusip.cusip
        self.assertEqual(expected_cusip, cusip)

        cusip = self.msft_ticker_from_id_triple.cusip
        self.assertEqual(expected_cusip, cusip)

    def test_history_metadata(self) -> None:
        """test history metadata"""
        expected_history_metadata = MOCK_TRADING_ITEM_DB[msft_trading_item_id][
            "metadata"
        ].model_copy()
        history_metadata = self.msft_ticker_from_ticker.history_metadata
        expected_exchange_code = "NasdaqGS"
        self.assertEqual(expected_history_metadata, history_metadata)
        self.assertEqual(expected_exchange_code, self.msft_ticker_from_ticker.exchange_code)

        history_metadata = self.msft_ticker_from_isin.history_metadata
        self.assertEqual(expected_history_metadata, history_metadata)
        self.assertEqual(expected_exchange_code, self.msft_ticker_from_isin.exchange_code)

        history_metadata = self.msft_ticker_from_cusip.history_metadata
        self.assertEqual(expected_history_metadata, history_metadata)
        self.assertEqual(expected_exchange_code, self.msft_ticker_from_cusip.exchange_code)

        history_metadata = self.msft_ticker_from_id_triple.history_metadata
        self.assertEqual(expected_history_metadata, history_metadata)
        self.assertEqual(expected_exchange_code, self.msft_ticker_from_id_triple.exchange_code)

    def test_price_chart(self) -> None:
        """test price chart"""
        expected_price_chart = image_open(
            BytesIO(
                MOCK_TRADING_ITEM_DB[msft_trading_item_id]["price_chart"]["2020-01-01"][
                    "2021-01-01"
                ]
            )
        )
        price_chart = self.msft_ticker_from_ticker.price_chart(
            start_date="2020-01-01", end_date="2021-01-01"
        )
        self.assertEqual(expected_price_chart, price_chart)

        price_chart = self.msft_ticker_from_isin.price_chart(
            start_date="2020-01-01", end_date="2021-01-01"
        )
        self.assertEqual(expected_price_chart, price_chart)

        price_chart = self.msft_ticker_from_cusip.price_chart(
            start_date="2020-01-01", end_date="2021-01-01"
        )
        self.assertEqual(expected_price_chart, price_chart)

        price_chart = self.msft_ticker_from_id_triple.price_chart(
            start_date="2020-01-01", end_date="2021-01-01"
        )
        self.assertEqual(expected_price_chart, price_chart)

    def test_info(self) -> None:
        """test info"""
        expected_info = MOCK_COMPANY_DB[msft_company_id]["info"]
        info = self.msft_ticker_from_ticker.info
        self.assertEqual(expected_info, info)

        info = self.msft_ticker_from_isin.info
        self.assertEqual(expected_info, info)

        info = self.msft_ticker_from_cusip.info
        self.assertEqual(expected_info, info)

        info = self.msft_ticker_from_id_triple.info
        self.assertEqual(expected_info, info)

    def test_name(self) -> None:
        """test name"""
        expected_name = MOCK_COMPANY_DB[msft_company_id]["info"]["name"]
        name = self.msft_ticker_from_ticker.name
        self.assertEqual(expected_name, name)

        name = self.msft_ticker_from_isin.name
        self.assertEqual(expected_name, name)

        name = self.msft_ticker_from_cusip.name
        self.assertEqual(expected_name, name)

        name = self.msft_ticker_from_id_triple.name
        self.assertEqual(expected_name, name)

    def test_founding_date(self) -> None:
        """test founding date"""
        expected_founding_date = datetime.strptime(
            MOCK_COMPANY_DB[msft_company_id]["info"]["founding_date"], "%Y-%m-%d"
        ).date()
        founding_date = self.msft_ticker_from_ticker.founding_date
        self.assertEqual(expected_founding_date, founding_date)

        founding_date = self.msft_ticker_from_cusip.founding_date
        self.assertEqual(expected_founding_date, founding_date)

        founding_date = self.msft_ticker_from_isin.founding_date
        self.assertEqual(expected_founding_date, founding_date)

        founding_date = self.msft_ticker_from_id_triple.founding_date
        self.assertEqual(expected_founding_date, founding_date)

    def test_earnings_call_datetimes(self) -> None:
        """test earnings call datetimes"""
        expected_earnings_call_datetimes = [
            datetime.fromisoformat(
                MOCK_COMPANY_DB[msft_company_id]["earnings_call_dates"]["earnings"][0]
            ).replace(tzinfo=timezone.utc)
        ]
        earnings_call_datetimes = self.msft_ticker_from_ticker.earnings_call_datetimes
        self.assertEqual(expected_earnings_call_datetimes, earnings_call_datetimes)

        earnings_call_datetimes = self.msft_ticker_from_isin.earnings_call_datetimes
        self.assertEqual(expected_earnings_call_datetimes, earnings_call_datetimes)

        earnings_call_datetimes = self.msft_ticker_from_cusip.earnings_call_datetimes
        self.assertEqual(expected_earnings_call_datetimes, earnings_call_datetimes)

        earnings_call_datetimes = self.msft_ticker_from_id_triple.earnings_call_datetimes
        self.assertEqual(expected_earnings_call_datetimes, earnings_call_datetimes)

    def test_income_statement(self) -> None:
        """test income statement"""
        # Extract statements data from the periods structure
        periods_data = INCOME_STATEMENT.model_dump(mode="json")["periods"]
        statements_data = {}
        for period_key, period_data in periods_data.items():
            period_statements = {}
            for statement in period_data["statements"]:
                for line_item in statement["line_items"]:
                    period_statements[line_item["name"]] = line_item["value"]
            statements_data[period_key] = period_statements

        expected_income_statement = (
            pd.DataFrame(statements_data).apply(pd.to_numeric).replace(np.nan, None)
        )

        income_statement = self.msft_ticker_from_ticker.income_statement()
        pd.testing.assert_frame_equal(expected_income_statement, income_statement)

        income_statement = self.msft_ticker_from_isin.income_statement()
        pd.testing.assert_frame_equal(expected_income_statement, income_statement)

        income_statement = self.msft_ticker_from_cusip.income_statement()
        pd.testing.assert_frame_equal(expected_income_statement, income_statement)

        income_statement = self.msft_ticker_from_id_triple.income_statement()
        pd.testing.assert_frame_equal(expected_income_statement, income_statement)

    def test_revenue(self) -> None:
        """test revenue"""
        line_item_response: LineItemResp = MOCK_COMPANY_DB[msft_company_id]["line_items"]["revenue"]

        line_item_data = {}
        for period_key, period_data in line_item_response.periods.items():
            line_item_data[period_key] = period_data.line_item.value

        expected_revenue = (
            pd.DataFrame({"line_item": line_item_data})
            .transpose()
            .apply(pd.to_numeric)
            .replace(np.nan, None)
            .set_index(pd.Index(["revenue"]))
        )
        revenue = self.msft_ticker_from_ticker.revenue()
        pd.testing.assert_frame_equal(expected_revenue, revenue)

        revenue = self.msft_ticker_from_isin.revenue()
        pd.testing.assert_frame_equal(expected_revenue, revenue)

        revenue = self.msft_ticker_from_cusip.revenue()
        pd.testing.assert_frame_equal(expected_revenue, revenue)

        revenue = self.msft_ticker_from_id_triple.revenue()
        pd.testing.assert_frame_equal(expected_revenue, revenue)

    def test_ticker_symbol(self):
        """test ticker symbol"""
        expected_ticker_symbol = "MSFT"
        self.assertEqual(expected_ticker_symbol, self.msft_ticker_from_ticker.ticker)
        self.assertEqual(expected_ticker_symbol, self.msft_ticker_from_isin.ticker)
        self.assertEqual(expected_ticker_symbol, self.msft_ticker_from_cusip.ticker)
        self.assertEqual(expected_ticker_symbol, self.msft_ticker_from_id_triple.ticker)

    def test_market_cap(self):
        """
        GIVEN a mock client
        WHEN the mock client receives a mock market cap response dict
        THEN the Ticker object can correctly extract market caps from the dict.
        """

        expected_response = [
            {"date": "2025-01-01", "market_cap": {"unit": "USD", "value": "3133802247084.00"}},
            {"date": "2025-01-02", "market_cap": {"unit": "USD", "value": "3112092395218.00"}},
        ]
        market_caps = self.msft_ticker_from_ticker.market_cap()
        assert market_caps == expected_response


class TestTranscript(TestCase):
    def setUp(self):
        """setup tests"""
        self.transcript_components = [
            {
                "component_type": "Presentation Operator Message",
                "person_name": "Operator",
                "text": "Good morning, and welcome to Microsoft's Fourth Quarter 2024 Earnings Conference Call.",
            },
            {
                "component_type": "Presenter Speech",
                "person_name": "Satya Nadella",
                "text": "Thank you for joining us today. We had an exceptional quarter with strong growth across all segments.",
            },
        ]
        self.transcript = Transcript(self.transcript_components)

    def test_transcript_length(self):
        """test transcript length"""
        self.assertEqual(len(self.transcript), 2)

    def test_transcript_indexing(self):
        """test transcript indexing"""
        self.assertEqual(
            self.transcript[0].person_name, self.transcript_components[0]["person_name"]
        )
        self.assertEqual(self.transcript[0].text, self.transcript_components[0]["text"])
        self.assertEqual(
            self.transcript[0].component_type, self.transcript_components[0]["component_type"]
        )
        self.assertEqual(
            self.transcript[1].person_name, self.transcript_components[1]["person_name"]
        )
        self.assertEqual(self.transcript[1].text, self.transcript_components[1]["text"])
        self.assertEqual(
            self.transcript[1].component_type, self.transcript_components[1]["component_type"]
        )

    def test_transcript_raw(self):
        """test transcript raw property"""
        expected_raw = "Operator: Good morning, and welcome to Microsoft's Fourth Quarter 2024 Earnings Conference Call.\n\nSatya Nadella: Thank you for joining us today. We had an exceptional quarter with strong growth across all segments."
        self.assertEqual(self.transcript.raw, expected_raw)


class TestEarnings(TestCase):
    def setUp(self):
        """setup tests"""
        self.kfinance_api_client = MockKFinanceApiClient()
        self.earnings = Earnings(
            kfinance_api_client=self.kfinance_api_client,
            name="Microsoft Corporation, Q4 2024 Earnings Call, Jul 25, 2024",
            datetime=datetime.fromisoformat("2024-07-25T21:30:00").replace(tzinfo=timezone.utc),
            key_dev_id=1916266380,
        )

    def test_earnings_attributes(self):
        """test earnings attributes"""
        self.assertEqual(
            self.earnings.name, "Microsoft Corporation, Q4 2024 Earnings Call, Jul 25, 2024"
        )
        self.assertEqual(self.earnings.key_dev_id, 1916266380)
        expected_datetime = datetime.fromisoformat("2024-07-25T21:30:00").replace(
            tzinfo=timezone.utc
        )
        self.assertEqual(self.earnings.datetime, expected_datetime)

    def test_earnings_transcript(self):
        """test earnings transcript property"""
        transcript = self.earnings.transcript
        self.assertIsInstance(transcript, Transcript)
        self.assertEqual(len(transcript), 2)
        self.assertEqual(transcript[0].person_name, "Operator")
        self.assertEqual(transcript[1].person_name, "Satya Nadella")


class TestCompanyEarnings(TestCase):
    def setUp(self):
        """setup tests"""
        self.kfinance_api_client = MockKFinanceApiClient()
        self.msft_company = Company(self.kfinance_api_client, msft_company_id)

    def test_company_earnings(self):
        """test company earnings method"""
        earnings_list = self.msft_company.earnings()
        self.assertEqual(len(earnings_list), 3)
        self.assertIsInstance(earnings_list[0], Earnings)
        self.assertEqual(earnings_list[0].key_dev_id, 1916266380)

    def test_company_earnings_with_date_filter(self):
        """test company earnings method with date filtering"""
        start_date = date(2024, 8, 1)
        end_date = date(2024, 12, 31)
        earnings_list = self.msft_company.earnings(start_date=start_date, end_date=end_date)
        self.assertEqual(len(earnings_list), 1)
        self.assertEqual(earnings_list[0].key_dev_id, 1916266381)

    @time_machine.travel(datetime(2025, 2, 1, 12, tzinfo=timezone.utc))
    def test_company_latest_earnings(self):
        """test company latest_earnings property"""
        latest_earnings = self.msft_company.latest_earnings
        self.assertEqual(latest_earnings.key_dev_id, 1916266382)

    @time_machine.travel(datetime(2024, 6, 1, 12, tzinfo=timezone.utc))
    def test_company_next_earnings(self):
        """test company next_earnings property"""
        next_earnings = self.msft_company.next_earnings
        self.assertEqual(next_earnings.key_dev_id, 1916266380)
