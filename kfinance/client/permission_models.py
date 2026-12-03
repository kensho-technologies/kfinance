from strenum import StrEnum


class Permission(StrEnum):
    BusinessRelationshipsPermission = "BusinessRelationshipsPermission"
    CompanyIntelligencePermission = "CompanyIntelligencePermission"
    CompanyRelationshipsPermission = "CompanyRelationshipsPermission"
    CompanyScreenerPermission = "CompanyScreenerPermission"
    CompetitorsPermission = "CompetitorsPermission"
    EarningsPermission = "EarningsPermission"
    EstimatesPermission = "EstimatesPermission"
    FilingsPermission = "FilingsPermission"
    GICSPermission = "GICSPermission"
    IDPermission = "IDPermission"
    ISCRSPermission = "ISCRSPermission"
    MergersPermission = "MergersPermission"
    OwnershipPermission = "OwnershipPermission"
    PremiumFinancialsPermission = "PremiumFinancialsPermission"
    PricingPermission = "PricingPermission"
    PrivateCompanyFinancialsPermission = "PrivateCompanyFinancialsPermission"
    PrivateCompanyFinancialsPermissionExcludeRedistribution = (
        "PrivateCompanyFinancialsPermissionExcludeRedistribution"
    )
    ProfessionalsPermission = "ProfessionalsPermission"
    SegmentsPermission = "SegmentsPermission"
    SnlBankRegPermission = "SnlBankRegPermission"
    SnlFundamentalsPermission = "SnlFundamentalsPermission"
    StatementsPermission = "StatementsPermission"
    TranscriptsPermission = "TranscriptsPermission"
    VisibleAlphaPermission = "VisibleAlphaPermission"
    VisibleAlphaPremiumPermission = "VisibleAlphaPremiumPermission"

    # These permissions are not used by the client, but some users may have these permissions
    # Having them listed here will prevent an avoidable KeyError exception being logged.
    OnlyStaffPermission = "OnlyStaffPermission"
    CUSIPPermission = "CUSIPPermission"

    # The former name of BusinessRelationshipsPermission. The API still reports it alongside the
    # current name so that clients released before the rename keep working.
    RelationshipPermission = "RelationshipPermission"

    # Ratings permissions and their sub-permission groupings.
    RatingsPermission = "RatingsPermission"
    RatingsTrialPermission = "RatingsTrialPermission"
    GI10YearHistoryPermission = "GI10YearHistoryPermission"
    GICurrentPermission = "GICurrentPermission"
    GIFullHistoryPermission = "GIFullHistoryPermission"
    PF10YearHistoryPermission = "PF10YearHistoryPermission"
    PFCurrentPermission = "PFCurrentPermission"
    PFFullHistoryPermission = "PFFullHistoryPermission"
    SF10YearHistoryPermission = "SF10YearHistoryPermission"
    SFCurrentPermission = "SFCurrentPermission"
    SFFullHistoryPermission = "SFFullHistoryPermission"
