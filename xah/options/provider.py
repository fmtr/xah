from __future__ import annotations

from typing import TYPE_CHECKING

from corio import Constants
from pydantic_acp import AcpSessionContext, ConfigOptionsProvider as AcpConfigOptionsProvider

from xah.obs import logger

if TYPE_CHECKING:
    from pydantic_acp import RuntimeAgent

    from xah.harness.deps import HarnessDeps
    from xah.options.base import Select
    from xah.server.acp.server import SessionAgentSource


class ConfigOptionsProvider(AcpConfigOptionsProvider):
    """

    Expose session dependency options through the ACP configuration API.

    """

    def __init__(self, source: SessionAgentSource[HarnessDeps]) -> None:
        """

        Read session options through the agent source's runtimes.

        """
        self._source = source

    def get_config_options(self, session: AcpSessionContext, agent: RuntimeAgent) -> list[Select]:
        """

        Return the session's visible configuration options.

        """
        del agent
        options = self._source.get_runtime(session).deps.options
        return [option for option in options if option.VISIBLE]

    def set_config_option(self, session: AcpSessionContext, agent: RuntimeAgent, config_id: str, value: str) -> None:
        """

        Apply a configuration value to the session's dependencies.

        """
        del agent
        runtime = self._source.get_runtime(session)
        logger.info(f"Setting config option {config_id} {Constants.ARROW_RIGHT} {value}")
        runtime.deps.set_config_value(config_id, value)
