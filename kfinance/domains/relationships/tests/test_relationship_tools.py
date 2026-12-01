import httpx2
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import BaseModel, ValidationError
import pytest
from strenum import StrEnum
from syrupy.assertion import SnapshotAssertion

from kfinance.client.kfinance import Client
from kfinance.client.permission_models import Permission
from kfinance.conftest import SPGI_ID_TRIPLE
from kfinance.domains.relationships.relationship_models import (
    BusinessRelationshipType,
    CompanyRelationshipType,
    RelatedCompany,
    RelationshipResponse,
    RelationshipSubtype,
    RelationshipType,
)
from kfinance.domains.relationships.relationship_tools import (
    GetBusinessRelationshipFromIdentifiersArgs,
    GetCompanyRelationshipFromIdentifiersArgs,
    GetRelationshipFromIdentifiers,
    GetRelationshipFromIdentifiersResp,
    fetch_relationship_from_company_id,
    get_relationship_from_identifiers,
)


class TestRelationships:
    expected_spgi_relationship_response = RelationshipResponse(
        current=[RelatedCompany(company_id=883103, company_name="CRISIL Limited")],
        previous=[
            RelatedCompany(company_id=472898, company_name="Morgan Stanley"),
            RelatedCompany(company_id=8182358, company_name="Eloqua, Inc."),
        ],
    )

    @pytest.mark.asyncio
    async def test_fetch_relationship_from_company_id(
        self, httpx_client: httpx2.AsyncClient, add_spgi_supplier_mock_resp: None
    ) -> None:
        """
        WHEN we fetch SPGI's supplier using SPGI's company id
        THEN we get back a RelationshipResponse with SPGI's suppliers.
        """

        resp = await fetch_relationship_from_company_id(
            company_id=SPGI_ID_TRIPLE.company_id,
            relationship_type=RelationshipType.supplier,
            httpx_client=httpx_client,
        )

        assert resp == self.expected_spgi_relationship_response

    @pytest.mark.asyncio
    async def test_get_relationship_from_identifiers(
        self, httpx_client: httpx2.AsyncClient, add_spgi_supplier_mock_resp: None
    ) -> None:
        """
        WHEN we fetch suppliers for SPGI and a non-existent company
        THEN we get back SPGI's suppliers and an error for the non-existent company.
        """

        expected_resp = GetRelationshipFromIdentifiersResp(
            relationship_type=RelationshipType.supplier,
            identifier_results={"SPGI": self.expected_spgi_relationship_response},
            identifier_info={"SPGI": SPGI_ID_TRIPLE},
            identifier_errors={
                "non-existent-company": [
                    "No identification triple found for the provided identifier: NON-EXISTENT-COMPANY of type: ticker"
                ]
            },
        )
        resp = await get_relationship_from_identifiers(
            identifiers=["SPGI", "non-existent-company"],
            relationship_type=RelationshipType.supplier,
            httpx_client=httpx_client,
        )

        assert resp == expected_resp

    @pytest.mark.asyncio
    async def test_get_relationship_omits_absent_statuses(
        self, httpx_client: httpx2.AsyncClient, add_spgi_supplier_mock_resp: None
    ) -> None:
        """
        GIVEN a response without the Company Relationships-only statuses
        WHEN we serialize the tool response
        THEN "pending" and "cancelled" are absent rather than empty.
        """

        resp = await get_relationship_from_identifiers(
            identifiers=["SPGI"],
            relationship_type=RelationshipType.supplier,
            httpx_client=httpx_client,
        )

        dumped = resp.model_dump(mode="json", exclude_none=True)
        assert set(dumped["results"]["SPGI"]["data"]) == {"current", "previous"}

    @pytest.mark.asyncio
    async def test_get_relationship_includes_cr_only_statuses(
        self, httpx_client: httpx2.AsyncClient, add_spgi_sponsored_fund_mock_resp: None
    ) -> None:
        """
        GIVEN a fund relationship response that includes all four statuses
        WHEN we fetch that relationship
        THEN "pending" and "cancelled" are surfaced alongside "current" and "previous".
        """

        resp = await get_relationship_from_identifiers(
            identifiers=["SPGI"],
            relationship_type=RelationshipType.sponsored_fund,
            httpx_client=httpx_client,
        )

        dumped = resp.model_dump(mode="json", exclude_none=True)
        assert dumped["results"]["SPGI"]["data"] == {
            "current": [{"company_id": "C_1", "company_name": "Company 1"}],
            "previous": [{"company_id": "C_2", "company_name": "Company 2"}],
            "pending": [{"company_id": "C_3", "company_name": "Company 3"}],
            "cancelled": [{"company_id": "C_4", "company_name": "Company 4"}],
        }

    @pytest.mark.asyncio
    async def test_get_relationship_surfaces_relationship_subtype(
        self, httpx_client: httpx2.AsyncClient, add_spgi_creditor_mock_resp: None
    ) -> None:
        """
        GIVEN a creditor response merged from both relationship datasets
        WHEN we fetch that relationship
        THEN the narrower Company Relationships rows keep their relationship_subtype and the
            general Business Relationships rows omit it.
        """

        resp = await get_relationship_from_identifiers(
            identifiers=["SPGI"],
            relationship_type=RelationshipType.creditor,
            httpx_client=httpx_client,
        )

        assert resp.identifier_results["SPGI"].current == [
            RelatedCompany(company_id=1, company_name="General Lender"),
            RelatedCompany(
                company_id=2,
                company_name="Private Placement Lender",
                relationship_subtype=RelationshipSubtype.bankruptcy_and_debt_private_placement,
            ),
        ]
        dumped = resp.model_dump(mode="json", exclude_none=True)
        assert dumped["results"]["SPGI"]["data"]["current"] == [
            {"company_id": "C_1", "company_name": "General Lender"},
            {
                "company_id": "C_2",
                "company_name": "Private Placement Lender",
                "relationship_subtype": "bankruptcy_and_debt_private_placement",
            },
        ]


class TestRelationshipTypeEnums:
    def test_dataset_enums_partition_relationship_type(self) -> None:
        """The two dataset enums together cover RelationshipType."""
        business = {relationship_type.value for relationship_type in BusinessRelationshipType}
        company = {relationship_type.value for relationship_type in CompanyRelationshipType}

        assert business | company == {
            relationship_type.value for relationship_type in RelationshipType
        }
        assert business & company == {"creditor", "borrower"}

    @pytest.mark.parametrize(
        "args_model, expected_enum, valid_value, invalid_value",
        [
            pytest.param(
                GetBusinessRelationshipFromIdentifiersArgs,
                BusinessRelationshipType,
                "supplier",
                "sponsored_fund",
                id="business relationships only",
            ),
            pytest.param(
                GetCompanyRelationshipFromIdentifiersArgs,
                CompanyRelationshipType,
                "sponsored_fund",
                "supplier",
                id="company relationships only",
            ),
        ],
    )
    def test_dataset_args_models_restrict_relationship_type(
        self,
        args_model: type[BaseModel],
        expected_enum: type[StrEnum],
        valid_value: str,
        invalid_value: str,
    ) -> None:
        """
        GIVEN an args model for a single dataset
        WHEN we inspect its json schema and validate a relationship type
        THEN only that dataset's types are advertised and accepted.
        """
        schema = args_model.model_json_schema()
        (relationship_type_def,) = (
            definition
            for name, definition in schema["$defs"].items()
            if name.endswith("RelationshipType")
        )
        assert set(relationship_type_def["enum"]) == {
            relationship_type.value for relationship_type in expected_enum
        }
        # The enum docstring is what pydantic emits as the parameter description.
        assert relationship_type_def["description"] == "The type of relationship"
        # creditor and borrower live in both datasets, so they stay available.
        assert {"creditor", "borrower"} <= set(relationship_type_def["enum"])

        args = args_model.model_validate(
            {"identifiers": ["SPGI"], "relationship_type": valid_value}
        )
        assert args.model_dump(mode="json")["relationship_type"] == valid_value

        with pytest.raises(ValidationError):
            args_model.model_validate({"identifiers": ["SPGI"], "relationship_type": invalid_value})


@pytest.mark.parametrize(
    "permissions",
    [
        pytest.param(None, id="default"),
        pytest.param({Permission.BusinessRelationshipsPermission}, id="business"),
        pytest.param({Permission.CompanyRelationshipsPermission}, id="company"),
        pytest.param(
            {
                Permission.BusinessRelationshipsPermission,
                Permission.CompanyRelationshipsPermission,
            },
            id="business+company",
        ),
    ],
)
def test_tool_definition_snapshot(
    mock_client: Client, permissions: set[Permission] | None, snapshot: SnapshotAssertion
) -> None:
    """The name, description, and argument schema served for each relationship entitlement."""
    tool = GetRelationshipFromIdentifiers(kfinance_client=mock_client)
    if permissions is not None:
        tool.apply_user_permissions(permissions)
    assert convert_to_openai_tool(tool) == snapshot
