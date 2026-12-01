import pytest

from kfinance.client.kfinance import Client
from kfinance.client.permission_models import Permission
from kfinance.domains.line_items.line_item_tools import GetFinancialLineItemFromIdentifiers
from kfinance.domains.line_items.line_item_tools_snl import (
    GetSnlBankRegFinancialLineItemFromIdentifiers,
)
from kfinance.domains.line_items.line_item_tools_va import (
    GetVisibleAlphaFinancialLineItemFromIdentifiers,
)
from kfinance.integrations.tool_calling.tool_calling_models import KfinanceTool


CIQ = GetFinancialLineItemFromIdentifiers
VA = GetVisibleAlphaFinancialLineItemFromIdentifiers
SNL = GetSnlBankRegFinancialLineItemFromIdentifiers
LINE_ITEM_TOOLS = {CIQ, VA, SNL}

STATEMENTS = Permission.StatementsPermission
VISIBLE_ALPHA = Permission.VisibleAlphaPermission
SNL_BANK_REG = Permission.SnlBankRegPermission


def referenced_tools(tool: KfinanceTool) -> set[type[KfinanceTool]]:
    """The other line-item tools that `tool`'s description refers the model to."""
    return {
        other
        for other in LINE_ITEM_TOOLS - {type(tool)}
        if f"`{other.model_fields['name'].default}`" in tool.description
    }


@pytest.mark.parametrize(
    "tool_cls, permissions, expected",
    [
        pytest.param(CIQ, {STATEMENTS}, set(), id="ciq alone"),
        pytest.param(CIQ, {STATEMENTS, VISIBLE_ALPHA}, {VA}, id="ciq + va"),
        pytest.param(CIQ, {STATEMENTS, SNL_BANK_REG}, {SNL}, id="ciq + snl"),
        pytest.param(VA, {VISIBLE_ALPHA}, set(), id="va alone"),
        pytest.param(
            VA, {VISIBLE_ALPHA, STATEMENTS, SNL_BANK_REG}, {CIQ, SNL}, id="va + ciq + snl"
        ),
        pytest.param(SNL, {SNL_BANK_REG}, set(), id="snl alone"),
        pytest.param(SNL, {SNL_BANK_REG, VISIBLE_ALPHA}, {VA}, id="snl + va"),
        pytest.param(
            SNL,
            {SNL_BANK_REG, Permission.PrivateCompanyFinancialsPermission},
            {CIQ},
            id="snl + ciq",
        ),
    ],
)
def test_description_refers_only_to_tools_the_user_can_call(
    mock_client: Client,
    tool_cls: type[KfinanceTool],
    permissions: set[Permission],
    expected: set[type[KfinanceTool]],
) -> None:
    tool = tool_cls(kfinance_client=mock_client)

    tool.apply_user_permissions(permissions)

    assert referenced_tools(tool) == expected


@pytest.mark.parametrize("tool_cls", LINE_ITEM_TOOLS)
def test_default_description_refers_to_every_other_tool(
    mock_client: Client, tool_cls: type[KfinanceTool]
) -> None:
    """Callers that never apply user permissions get the description for all permissions."""
    tool = tool_cls(kfinance_client=mock_client)

    assert referenced_tools(tool) == LINE_ITEM_TOOLS - {tool_cls}
