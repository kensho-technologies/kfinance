from strenum import StrEnum


class Permission(StrEnum):
    CompetitorsPermission = "CompetitorsPermission"
    EarningsPermission = "EarningsPermission"
    GICSPermission = "GICSPermission"
    IDPermission = "IDPermission"
    ISCRSPermission = "ISCRSPermission"
    MergersPermission = "MergersPermission"
    PricingPermission = "PricingPermission"
    BusinessRelationshipsPermission = "BusinessRelationshipsPermission"
    CompanyRelationshipsPermission = "CompanyRelationshipsPermission"
    SegmentsPermission = "SegmentsPermission"
    StatementsPermission = "StatementsPermission"
    TranscriptsPermission = "TranscriptsPermission"
    PrivateCompanyFinancialsPermission = "PrivateCompanyFinancialsPermission"
    CompanyIntelligencePermission = "CompanyIntelligencePermission"
    EstimatesPermission = "EstimatesPermission"
    ProfessionalsPermission = "ProfessionalsPermission"
    OwnershipPermission = "OwnershipPermission"
    VisibleAlphaPermission = "VisibleAlphaPermission"
    VisibleAlphaPremiumPermission = "VisibleAlphaPremiumPermission"
    RatingsTrialPermission = "RatingsTrialPermission"
    SnlBankRegPermission = "SnlBankRegPermission"
    # These permissions are not used by the client, but some users may have these permissions
    # Having them listed here will prevent an avoidable KeyError exception being logged.
    OnlyStaffPermission = "OnlyStaffPermission"
    # The former name of BusinessRelationshipsPermission. The API still reports it alongside the
    # current name so that clients released before the rename keep working.
    RelationshipPermission = "RelationshipPermission"
    PrivateCompanyFinancialsPermissionExcludeRedistribution = (
        "PrivateCompanyFinancialsPermissionExcludeRedistribution"
    )
    RatingsPermission = "RatingsPermission"
    GI10YearHistoryPermission = "GI10YearHistoryPermission"
    GICurrentPermission = "GICurrentPermission"
    GIFullHistoryPermission = "GIFullHistoryPermission"
    PF10YearHistoryPermission = "PF10YearHistoryPermission"
    PFCurrentPermission = "PFCurrentPermission"
    PFFullHistoryPermission = "PFFullHistoryPermission"
    SF10YearHistoryPermission = "SF10YearHistoryPermission"
    SFCurrentPermission = "SFCurrentPermission"
    SFFullHistoryPermission = "SFFullHistoryPermission"
    CompanyScreenerPermission = "CompanyScreenerPermission"
    SubmitFeedbackPermission = "SubmitFeedbackPermission"
