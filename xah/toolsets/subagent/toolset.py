import asyncio

from corio import strings
from corio.function import ccp, cp
from corio.iterator import ilist

from xah.class_collections import classes
from xah.commands.cancel import CancelAll
from xah.harness.controller.base import Controller
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset


class Subagent(Toolset):
    """

    Delegate work to persistent agents. Wait for completion feedback rather than polling.

    """

    Command = CancelAll

    @ccp
    def usage(cls) -> str:
        """

        Shared guidance for delegating, waiting and answering permissions.

        """
        from xah.toolsets.subagent.approve import Approve
        from xah.toolsets.subagent.close import Close
        from xah.toolsets.subagent.inspect import Inspect
        from xah.toolsets.subagent.result import Result
        from xah.toolsets.subagent.send import Send
        from xah.toolsets.subagent.status import Status
        from xah.toolsets.utils.sleep import Sleep
        from xah.toolsets.utils.toolset import Utils

        text = strings.trim(f"""
            # {cls.name}

            - Continue other work while waiting for completion feedback. Don't duplicate delegated work.
            - Use `tool.{Utils.get_name(Sleep)}` if there's nothing else to do. Don't repeatedly poll `tool.{cls.get_name(Status)}`.
            - Use `tool.{cls.get_name(Inspect)}` view=activity, tail=True for recent calls and failures. Filter by exact tool_name, e.g. "python.test". Event counts are not progress.
            - Use view=history for turn status and `tool.{cls.get_name(Result)}` for replies. A completed turn is not proof of a valid answer or finished assignment.
            - Discover advertised slash commands with `tool.{cls.get_name(Inspect)}` view=commands. Send `/name arguments` with `tool.{cls.get_name(Send)}`.
            - Review permission requests with `tool.{cls.get_name(Inspect)}` view=pending and answer with `tool.{cls.get_name(Approve)}`.
            - Keep the agent open for follow-ups. Use `tool.{cls.get_name(Send)}` with the same ID to retain context.
            - Use `tool.{cls.get_name(Close)}` only when finished. A closed conversation cannot be resumed.
        """)
        return text

    @cp
    def agents(self) -> ilist[Controller]:
        """

        Live subagent controllers keyed by agent ID.

        """
        return ilist()

    @cp
    def cancellations(self) -> list[str]:
        """

        Pending cancellation notices queued for the parent agent.

        """
        return []

    def cancellation_notice(self, agent: Controller) -> str:
        """

        Feedback text explaining a cancelled turn and how to continue.

        """
        from xah.toolsets.subagent.send import Send

        turn = agent.turns[-1]
        send = self.get_name(Send)
        notice = strings.trim(f"""
            Agent `{agent.id}` turn {turn.number} was cancelled. Its session remains open.
            Use `{send}` to continue only if still needed.
        """)
        return notice

    async def cancel_turns(self) -> None:
        """

        Cancel every running agent and queue its continuation notice.

        """
        from xah.harness.controller.status import Status

        for agent in self.agents:
            if agent.status == Status.RUNNING:
                agent.notify = None
                self.cancellations.append(self.cancellation_notice(agent))
        await asyncio.gather(*(agent.cancel() for agent in self.agents))

    async def close_session(self) -> None:
        """

        Close all agents and empty the registry.

        """
        await asyncio.gather(*(agent.close() for agent in self.agents))
        self.agents.clear()

    @classes
    def Tools(cls) -> list[type[Tool]]:
        """

        Subagent delegation tools exposed by this toolset.

        """
        from xah.toolsets.subagent.cancel import Cancel
        from xah.toolsets.subagent.approve import Approve
        from xah.toolsets.subagent.close import Close
        from xah.toolsets.subagent.configure import Configure
        from xah.toolsets.subagent.inspect import Inspect
        from xah.toolsets.subagent.result import Result
        from xah.toolsets.subagent.send import Send
        from xah.toolsets.subagent.start import Start
        from xah.toolsets.subagent.status import Status

        return [Start, Send, Status, Inspect, Approve, Result, Configure, Cancel, Close]
