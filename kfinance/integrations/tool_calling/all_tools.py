from kfinance.domains.capitalizations.capitalization_tools import GetCapitalizationFromIdentifiers
from kfinance.domains.companies.company_tools import (
    GetCompanyDescriptionFromIdentifiers,
    GetCompanyOtherNamesFromIdentifiers,
    GetCompanySummaryFromIdentifiers,
    GetFinancialAuditorsFromIdentifiers,
    GetInfoFromIdentifiers,
)
from kfinance.domains.competitors.competitor_tools import GetCompetitorsFromIdentifiers
from kfinance.domains.corporate_tree.corporate_tree_tools import (
    GetUltimateParentPathsFromIdentifiers,
    SearchCorporateTreeFromIdentifiers,
)
from kfinance.domains.cusip_and_isin.cusip_and_isin_tools import (
    GetCusipFromIdentifiers,
    GetIsinFromIdentifiers,
)
from kfinance.domains.earnings.earning_tools import (
    GetEarningsFromIdentifiers,
    GetTranscriptFromKeyDevId,
)
from kfinance.domains.estimates.estimates_tools import (
    GetAnalystRecommendationsFromIdentifiers,
    GetConsensusEstimatesFromIdentifiers,
    GetConsensusTargetPriceFromIdentifiers,
    GetGuidanceFromIdentifiers,
)
from kfinance.domains.estimates.estimates_tools_va import (
    GetVisibleAlphaConsensusEstimatesFromIdentifiers,
)
from kfinance.domains.key_developments.key_devs_tools import GetKeyDevsFromIdentifier
from kfinance.domains.line_items.line_item_tools import GetFinancialLineItemFromIdentifiers
from kfinance.domains.line_items.line_item_tools_snl import (
    GetSnlBankRegFinancialLineItemFromIdentifiers,
)
from kfinance.domains.line_items.line_item_tools_va import (
    GetVisibleAlphaFinancialLineItemFromIdentifiers,
)
from kfinance.domains.mergers_and_acquisitions.merger_and_acquisition_tools import (
    GetMergersFromIdentifiers,
    GetMergersInfoFromTransactionIds,
)
from kfinance.domains.ownership.ownership_tools import (
    GetHoldingsFromIdentifiers,
    GetInsiderActivityFromIdentifiers,
    GetOwnersFromIdentifiers,
)
from kfinance.domains.prices.price_tools import (
    GetHistoryMetadataFromIdentifiers,
    GetPricesFromIdentifiers,
)
from kfinance.domains.professionals.professionals_tools import (
    GetProfessionalsFromIdentifiers,
    GetProfessionalsFromPersonIds,
)
from kfinance.domains.ratings.ratings_tools import (
    GetIssuerRatingsFromIdentifiers,
    GetSecurityRatingsFromIdentifiers,
)
from kfinance.domains.relationships.relationship_tools import GetRelationshipFromIdentifiers
from kfinance.domains.rounds_of_funding.rounds_of_funding_tools import (
    GetFundingSummaryFromIdentifiers,
    GetRoundsOfFundingFromIdentifiers,
    GetRoundsOfFundingInfoFromTransactionIds,
)
from kfinance.domains.segments.segment_tools import GetSegmentsFromIdentifiers
from kfinance.domains.segments.segment_tools_va import GetVisibleAlphaSegmentsFromIdentifiers
from kfinance.domains.statements.statement_tools import GetFinancialStatementFromIdentifiers
from kfinance.domains.surprise.surprise_tools_va import GetVisibleAlphaSurprisesFromIdentifiers
from kfinance.integrations.tool_calling.static_tools.get_latest import GetLatest
from kfinance.integrations.tool_calling.static_tools.get_n_quarters_ago import GetNQuartersAgo
from kfinance.integrations.tool_calling.tool_calling_models import KfinanceTool


# A list of all available tools
ALL_TOOLS: list[type[KfinanceTool]] = [
    # Static / no API call tools
    GetLatest,
    GetNQuartersAgo,
    # Relationships
    GetRelationshipFromIdentifiers,
    # Capitalizations
    GetCapitalizationFromIdentifiers,
    # Companies
    GetInfoFromIdentifiers,
    # Company Intelligence
    GetCompanyOtherNamesFromIdentifiers,
    GetCompanySummaryFromIdentifiers,
    GetCompanyDescriptionFromIdentifiers,
    GetFinancialAuditorsFromIdentifiers,
    # Competitors
    GetCompetitorsFromIdentifiers,
    # Cusip and Isin
    GetCusipFromIdentifiers,
    GetIsinFromIdentifiers,
    # Earnings
    GetEarningsFromIdentifiers,
    GetTranscriptFromKeyDevId,
    # Key Developments
    GetKeyDevsFromIdentifier,
    # Line Items
    GetFinancialLineItemFromIdentifiers,
    GetVisibleAlphaFinancialLineItemFromIdentifiers,
    GetSnlBankRegFinancialLineItemFromIdentifiers,
    # Prices
    GetPricesFromIdentifiers,
    GetHistoryMetadataFromIdentifiers,
    # Professionals
    GetProfessionalsFromIdentifiers,
    GetProfessionalsFromPersonIds,
    # Segments
    GetSegmentsFromIdentifiers,
    GetVisibleAlphaSegmentsFromIdentifiers,
    # Statements
    GetFinancialStatementFromIdentifiers,
    # Mergers & Acquisitions
    GetMergersInfoFromTransactionIds,
    GetMergersFromIdentifiers,
    # Rounds of Funding
    GetRoundsOfFundingFromIdentifiers,
    GetRoundsOfFundingInfoFromTransactionIds,
    GetFundingSummaryFromIdentifiers,
    # Estimates
    GetConsensusEstimatesFromIdentifiers,
    GetVisibleAlphaConsensusEstimatesFromIdentifiers,
    GetGuidanceFromIdentifiers,
    GetConsensusTargetPriceFromIdentifiers,
    GetAnalystRecommendationsFromIdentifiers,
    # Ratings
    GetIssuerRatingsFromIdentifiers,
    GetSecurityRatingsFromIdentifiers,
    # Corporate Tree
    GetUltimateParentPathsFromIdentifiers,
    SearchCorporateTreeFromIdentifiers,
    # Surprise
    GetVisibleAlphaSurprisesFromIdentifiers,
    # Ownership
    GetOwnersFromIdentifiers,
    GetHoldingsFromIdentifiers,
    GetInsiderActivityFromIdentifiers,
]
