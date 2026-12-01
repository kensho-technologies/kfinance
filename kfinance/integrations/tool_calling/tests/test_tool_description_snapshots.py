"""Snapshots of the tool definitions the LLM sees, so every prompt change shows up in review.

Update after an intended change with `pytest --snapshot-update` and review the `.ambr` diff.
"""

from itertools import combinations

from langchain_core.utils.function_calling import convert_to_openai_tool
import pytest
from syrupy.assertion import SnapshotAssertion

from kfinance.client.kfinance import Client
from kfinance.client.permission_models import Permission
from kfinance.domains.line_items.line_item_tools import (
    CAPITAL_IQ_LINE_ITEM_PERMISSIONS,
    SNL_LINE_ITEM_PERMISSIONS,
    VISIBLE_ALPHA_LINE_ITEM_PERMISSIONS,
    GetFinancialLineItemFromIdentifiers,
)
from kfinance.domains.line_items.line_item_tools_snl import (
    GetSnlBankRegFinancialLineItemFromIdentifiers,
)
from kfinance.domains.line_items.line_item_tools_va import (
    GetVisibleAlphaFinancialLineItemFromIdentifiers,
)
from kfinance.integrations.tool_calling.all_tools import ALL_TOOLS
from kfinance.integrations.tool_calling.tool_calling_models import KfinanceTool


# ponytail: SNL is listed explicitly until it is registered in ALL_TOOLS.
SNAPSHOT_TOOLS: list[type[KfinanceTool]] = [
    *ALL_TOOLS,
    GetSnlBankRegFinancialLineItemFromIdentifiers,
]

LINE_ITEM_TOOLS: list[type[KfinanceTool]] = [
    GetFinancialLineItemFromIdentifiers,
    GetVisibleAlphaFinancialLineItemFromIdentifiers,
    GetSnlBankRegFinancialLineItemFromIdentifiers,
]
LINE_ITEM_SOURCE_PERMISSIONS: dict[str, set[Permission]] = {
    "ciq": CAPITAL_IQ_LINE_ITEM_PERMISSIONS,
    "va": VISIBLE_ALPHA_LINE_ITEM_PERMISSIONS,
    "snl": SNL_LINE_ITEM_PERMISSIONS,
}
# Every non-empty combination of line-item data sources a user can be entitled to.
LINE_ITEM_PROFILES = [
    profile
    for size in range(1, len(LINE_ITEM_SOURCE_PERMISSIONS) + 1)
    for profile in combinations(LINE_ITEM_SOURCE_PERMISSIONS, size)
]


def tool_name(tool_cls: type[KfinanceTool]) -> str:
    return tool_cls.model_fields["name"].default


@pytest.mark.parametrize("tool_cls", SNAPSHOT_TOOLS, ids=tool_name)
def test_default_tool_definition(
    mock_client: Client, tool_cls: type[KfinanceTool], snapshot: SnapshotAssertion
) -> None:
    """The name, description, and argument schema served when no user permissions apply."""
    assert convert_to_openai_tool(tool_cls(kfinance_client=mock_client)) == snapshot


@pytest.mark.parametrize("profile", LINE_ITEM_PROFILES, ids="+".join)
def test_line_item_descriptions_for_profile(
    mock_client: Client, profile: tuple[str, ...], snapshot: SnapshotAssertion
) -> None:
    """The line-item tools a user with these data sources gets, and their descriptions."""
    permissions = set().union(*(LINE_ITEM_SOURCE_PERMISSIONS[source] for source in profile))
    descriptions = {}
    for tool_cls in LINE_ITEM_TOOLS:
        tool = tool_cls(kfinance_client=mock_client)
        if tool.accepted_permissions is None or tool.accepted_permissions & permissions:
            tool.apply_user_permissions(permissions)
            descriptions[tool.name] = tool.description
    assert descriptions == snapshot
