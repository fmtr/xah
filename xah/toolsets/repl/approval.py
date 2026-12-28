from contextvars import ContextVar
from enum import StrEnum, auto

from acp.schema import PermissionOption
from pydantic_ai import ToolApproved, ToolDenied
from pydantic_acp import AcpSessionContext
from pydantic_acp.approval_store import ApprovalPolicy

from xah.server.acp.server import ApprovalBridgeMetadata


class OptionId(StrEnum):
    """

    Permission option ids added by the cell-scoped approval bridge.

    """

    ALLOW_CELL = auto()


class CellDeclined(Exception):
    """

    Signal that a tool call was declined for the current cell.

    """


scope = ContextVar[set[str] | None]('cell_grants', default=None)


class CellBridge(ApprovalBridgeMetadata):
    """

    Approval bridge that can grant matching calls for one REPL cell.

    """

    def _build_permission_options(self) -> list[PermissionOption]:
        """

        Add the cell-scoped allow option during cell execution.

        """
        options = super()._build_permission_options()
        if scope.get() is not None:
            options.insert(1, PermissionOption(
                option_id=OptionId.ALLOW_CELL, name='Allow matching calls for this cell', kind='allow_once',
            ))
        return options

    def _selected_option_to_result(self, option_id: str) -> ToolApproved | ToolDenied | None:
        """

        Approve the call when the cell-scoped option was chosen.

        """
        if option_id == OptionId.ALLOW_CELL and scope.get() is not None:
            return ToolApproved()
        return super()._selected_option_to_result(option_id)

    def _remember_policy(self, *, session: AcpSessionContext, approval_policy_key: str, option_id: str) -> None:
        """

        Record cell grants instead of a session-wide policy.

        """
        grants = scope.get()
        if option_id == OptionId.ALLOW_CELL and grants is not None:
            grants.add(approval_policy_key)
            return
        super()._remember_policy(session=session, approval_policy_key=approval_policy_key, option_id=option_id)

    def _get_remembered_policy(self, session: AcpSessionContext, approval_policy_key: str) -> ApprovalPolicy | None:
        """

        Check session policy first, then this cell's grants.

        """
        saved = super()._get_remembered_policy(session, approval_policy_key)
        if saved is not None:
            return saved
        grants = scope.get()
        if grants is not None and approval_policy_key in grants:
            return 'allow'
        return None
