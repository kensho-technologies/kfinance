"""Line-item data-source entitlements, for snapshotting the permission-dependent descriptions."""

from itertools import combinations

from kfinance.client.permission_models import Permission
from kfinance.domains.line_items.line_item_tools import (
    CAPITAL_IQ_LINE_ITEM_PERMISSIONS,
    SNL_LINE_ITEM_PERMISSIONS,
    VISIBLE_ALPHA_LINE_ITEM_PERMISSIONS,
)
from kfinance.integrations.tool_calling.tool_calling_models import KfinanceTool


LINE_ITEM_SOURCE_PERMISSIONS: dict[str, set[Permission]] = {
    "ciq": CAPITAL_IQ_LINE_ITEM_PERMISSIONS,
    "va": VISIBLE_ALPHA_LINE_ITEM_PERMISSIONS,
    "snl": SNL_LINE_ITEM_PERMISSIONS,
}


def profile_permissions(profile: tuple[str, ...]) -> set[Permission]:
    return set().union(*(LINE_ITEM_SOURCE_PERMISSIONS[source] for source in profile))


def profiles_granting(tool_cls: type[KfinanceTool]) -> list[tuple[str, ...]]:
    """Every non-empty combination of line-item data sources that grants `tool_cls`."""
    accepted = tool_cls.model_fields["accepted_permissions"].default
    return [
        profile
        for size in range(1, len(LINE_ITEM_SOURCE_PERMISSIONS) + 1)
        for profile in combinations(LINE_ITEM_SOURCE_PERMISSIONS, size)
        if accepted is None or accepted & profile_permissions(profile)
    ]
