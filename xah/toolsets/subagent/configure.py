from xah.server.acp.client import Options
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Kinds
from xah.toolsets.subagent.base import AgentInput, Managed
from xah.toolsets.subagent.toolset import Subagent


class Input(AgentInput):
    """

    Agent to reconfigure and the option values to apply.

    """

    options: Options

    @property
    def title(self) -> str:
        """

        Projected title naming the agent and option keys.

        """
        keys = ', '.join(self.options)
        return f'Configure agent `{self.id}` · {keys}'


class Configuration(Output):
    """

    Configuration values held by a subagent.

    """

    options: Exposed[Options]

    @property
    def title(self) -> str:
        """

        Input title with the applied option count.

        """
        return f'{self.request.input.title} · {len(self.options)} options'


class Configure(Managed[Subagent], Input):
    """

    Set options between turns. Use Inspect with view=config for IDs and values.
    Model changes take effect before the remaining options are validated.

    """

    KIND = Kinds.SWITCH_MODE

    async def run(self) -> Configuration:
        """

        Apply the options and return the values now in effect.

        """
        agent = self.controller
        await agent.configure(self.options)
        applied = {item.id: item.current_value for item in agent.config if item.id in self.options}
        return Configuration(options=applied)
