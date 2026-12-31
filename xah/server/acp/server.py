from __future__ import annotations

from functools import partial
from json import dumps
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Generic, TypeVar
from acp.exceptions import RequestError
from acp.schema import ContentToolCallContent, TextContentBlock, ToolCallUpdate
from corio import Path, Constants, strings
from corio.iterator import ilist
from xah.obs import logger
from xah.server.acp.payload import ToolPayload
from xah.server.acp.usage import UsageReporterRegistry
from pydantic_ai.tools import DeferredToolRequests, DeferredToolResults, ToolDenied
from pydantic_ai import Agent
from pydantic_acp import (
    AcpSessionContext,
    NativeApprovalBridge,
    PermissionRequestContext,
    DefaultPermissionToolCallBuilder,
)
from pydantic_acp.approvals import ApprovalResolution
from xah.harness.base import HarnessAcp
from xah.harness.deps import HarnessDeps
from xah.toolsets.base.tool import Validation

if TYPE_CHECKING:
    from collections.abc import Sequence

    from acp.interfaces import Client as AcpClient
    from pydantic_acp.bridges import CapabilityBridge
    from pydantic_acp.projection import ProjectionMap, ToolClassifier

    from xah.settings import Settings
    from xah.toolsets.base.common import ToolsetBase


DepsT = TypeVar("DepsT", bound=HarnessDeps)


@dataclass(frozen=True, slots=True, kw_only=True)
class PermissionRequestContextMetadata(PermissionRequestContext):
    """

    Approval request context carrying the tool's validation messages.

    """

    metadata: Validation


class PermissionToolCallBuilderMetadata(DefaultPermissionToolCallBuilder):
    """

    Render an approval prompt with the tool's own explanation of the call.

    """

    def build_tool_call_update(
        self,
        context: PermissionRequestContextMetadata,
    ) -> ToolCallUpdate:
        """

        Append the tool's approval explanation to the rendered call.

        """
        update = super().build_tool_call_update(context)
        if not context.metadata.messages.approval.text:
            return update

        content = list(update.content or [])
        content.append(
            ContentToolCallContent(
                type="content",
                content=TextContentBlock(
                    type="text",
                    text=context.metadata.messages.approval.text,
                ),
            ),
        )
        return update.model_copy(update={"content": content})


@dataclass(slots=True, kw_only=True)
class ApprovalBridgeMetadata(NativeApprovalBridge):
    """

    Resolve deferred tool approvals using the toolset's validation metadata.

    """

    source: SessionAgentSource

    async def after_decline(
        self,
        session: AcpSessionContext,
        tool_call_id: str,
        tool_name: str,
        tool_args: dict[str, Any],
    ) -> None:
        """

        Let the owning toolset clean up state for a declined tool call.

        """
        toolsets = self.source.get_runtime(session).deps.toolsets
        if toolset := toolsets.for_tool(tool_name, default=None):
            await toolset.after_decline(tool_call_id)

    async def resolve_deferred_approvals(
        self,
        *,
        client: AcpClient,
        session: AcpSessionContext,
        requests: DeferredToolRequests,
        classifier: ToolClassifier,
        projection_map: ProjectionMap | None = None,
    ) -> ApprovalResolution:
        """

        Ask the client about each pending approval and collect the deferred results.

        """
        deferred_results = DeferredToolResults(metadata=dict(requests.metadata))
        for tool_call in requests.approvals:
            raw_input = tool_call.args_as_dict()
            approval_policy_key = classifier.approval_policy_key(tool_call.tool_name, raw_input)
            metadata = Validation(**requests.metadata.get(tool_call.tool_call_id, {}))
            remembered_policy = None
            if not metadata.requestable:
                remembered_policy = self._get_remembered_policy(session, approval_policy_key)
            if remembered_policy is not None:
                selected_result = self._policy_to_result(remembered_policy)
                if isinstance(selected_result, ToolDenied):
                    await self.after_decline(
                        session,
                        tool_call.tool_call_id,
                        tool_call.tool_name,
                        raw_input,
                    )
                deferred_results.approvals[tool_call.tool_call_id] = selected_result
                continue

            options = self._build_permission_options()
            if metadata.requestable:
                options = [option for option in options if option.option_id in {'allow_once', 'reject_once'}]
                for option in options:
                    if option.option_id == 'allow_once':
                        option.name = 'Allow and switch this toolset to Auto'

            context = PermissionRequestContextMetadata(
                session=session,
                tool_call=tool_call,
                raw_input=dict(raw_input),
                cwd=session.cwd,
                classifier=classifier,
                projection_map=projection_map,
                metadata=metadata,
            )
            update = PermissionToolCallBuilderMetadata().build_tool_call_update(context)
            if ToolPayload.oversized(update):
                await self.after_decline(session, tool_call.tool_call_id, tool_call.tool_name, raw_input)
                deferred_results.approvals[tool_call.tool_call_id] = ToolDenied(
                    message='Approval request too large to display. Split the operation into smaller calls.',
                )
                continue
            permission_response = await client.request_permission(
                options=options,
                session_id=session.session_id,
                tool_call=update,
            )
            outcome = permission_response.outcome
            if outcome.outcome == "cancelled":
                await self.after_decline(
                    session,
                    tool_call.tool_call_id,
                    tool_call.tool_name,
                    raw_input,
                )
                return ApprovalResolution(
                    deferred_tool_results=deferred_results,
                    cancelled=True,
                    cancelled_tool_call=tool_call,
                )

            if metadata.requestable and outcome.option_id not in {'allow_once', 'reject_once'}:
                raise RequestError.invalid_request({'optionId': outcome.option_id})
            selected_result = self._selected_option_to_result(outcome.option_id)
            if selected_result is None:
                raise RequestError.invalid_request({"optionId": outcome.option_id})
            if isinstance(selected_result, ToolDenied):

                if metadata.messages.decline.text:
                    msg = strings.trim(
                        "The tool call was denied.",
                        metadata.messages.decline.text,
                    )

                    selected_result = ToolDenied(message=msg)

                await self.after_decline(
                    session,
                    tool_call.tool_call_id,
                    tool_call.tool_name,
                    raw_input,
                )

            self._remember_policy(
                session=session,
                approval_policy_key=approval_policy_key,
                option_id=outcome.option_id,
            )
            deferred_results.approvals[tool_call.tool_call_id] = selected_result

        return ApprovalResolution(deferred_tool_results=deferred_results)


class SessionAgentSource(ilist[HarnessAcp[DepsT]], Generic[DepsT]):
    """

    Provide harness agents and dependencies for ACP sessions.

    """

    def __init__(
        self,
        harness_type: type[HarnessAcp[DepsT]],
        settings: Settings,
        usage_reporters: UsageReporterRegistry,
        capability_bridges: Sequence[CapabilityBridge] = (),
        projection_maps: ilist[type[ToolsetBase]] | None = None,
    ) -> None:
        """

        Store the harness type, settings, and session plumbing.

        """
        super().__init__()
        self.harness_type = harness_type
        self.settings = settings
        self.bridges = tuple(capability_bridges)
        self.projection_maps = projection_maps
        self.usage_reporters = usage_reporters
        self.client_info = None
        self.publish_config = None
        self.notify = None

    def get_runtime(self, session: AcpSessionContext) -> HarnessAcp[DepsT]:
        """

        Return the harness for a session, starting one on first use.

        """
        runtime = self.session_id.get(session.session_id)
        if runtime is not None:
            return runtime

        runtime = self.harness_type(
            session=session,
            bridges=self.bridges,
            usage_reporters=self.usage_reporters,
        )
        message = f"ACP session started: {session.session_id}"
        if self.client_info is not None:
            message += f" (client: {self.client_info.name} {self.client_info.version})"
        logger.info(message)
        if self.projection_maps is not None and not self.projection_maps:
            # AdapterConfig is created before ACP supplies a session and keeps
            # this same list. Populate it in place once tools can be built.
            self.projection_maps.extend(runtime.maps)
        self.append(runtime)
        return runtime

    async def get_agent(self, session: AcpSessionContext) -> Agent[DepsT, str]:
        """

        Return the session's agent after its provider startup completes.

        """
        runtime = self.get_runtime(session)
        if self.notify is not None:
            runtime.deps._notify = partial(self.notify, session.session_id)
        # The first session response must include the models clients can restore defaults for.
        await runtime.provider_startup
        if self.publish_config is not None:
            runtime.deps._config_update = partial(self.publish_config, session, runtime.agent)
        return runtime.agent

    async def close_session(self, session: AcpSessionContext) -> None:
        """

        Close the session's toolsets and drop its harness.

        """
        runtime = self.session_id.get(session.session_id)
        if runtime is None:
            return
        runtime.deps._notify = None
        await runtime.deps.toolsets.repl.close_session()
        for toolset in runtime.deps.toolsets.all:
            await toolset.close_session()
        self.remove(runtime)

    async def get_deps(
        self,
        session: AcpSessionContext,
        agent: Agent[DepsT, str],
    ) -> DepsT:
        """

        Return the session's harness dependencies.

        """
        del agent
        return self.get_runtime(session).deps
