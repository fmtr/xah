from contextvars import ContextVar
from enum import StrEnum, auto

from acp.schema import PermissionOption
from pydantic_ai import ToolApproved
from xah.server.acp.server import ApprovalBridgeMetadata


class OptionId(StrEnum):
    ALLOW_CELL = auto()


class CellDeclined(Exception):
    pass


scope = ContextVar[set[str] | None]('cell_grants', default=None)


class CellBridge(ApprovalBridgeMetadata):
    def _build_permission_options(self):
        options = super()._build_permission_options()
        if scope.get() is not None:
            options.insert(1, PermissionOption(
                option_id=OptionId.ALLOW_CELL, name='Allow matching calls for this cell', kind='allow_once',
            ))
        return options

    def _selected_option_to_result(self, option_id):
        if option_id == OptionId.ALLOW_CELL and scope.get() is not None:
            return ToolApproved()
        return super()._selected_option_to_result(option_id)

    def _remember_policy(self, *, session, approval_policy_key, option_id):
        grants = scope.get()
        if option_id == OptionId.ALLOW_CELL and grants is not None:
            grants.add(approval_policy_key)
            return
        super()._remember_policy(session=session, approval_policy_key=approval_policy_key, option_id=option_id)

    def _get_remembered_policy(self, session, approval_policy_key):
        saved = super()._get_remembered_policy(session, approval_policy_key)
        if saved is not None:
            return saved
        grants = scope.get()
        if grants is not None and approval_policy_key in grants:
            return 'allow'
        return None
