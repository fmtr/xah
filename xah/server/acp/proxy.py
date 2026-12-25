from __future__ import annotations

from typing import TYPE_CHECKING

from acp.schema import (
    BooleanConfigOptionCapabilities,
    ClientSessionCapabilities,
    SessionConfigOptionsCapabilities,
)
from acpremote import RemoteProxyAgent

if TYPE_CHECKING:
    from typing import Any

    from acp.schema import InitializeResponse


class Proxy(RemoteProxyAgent):
    """

    Remote ACP proxy that advertises boolean session configuration options.

    """

    async def initialize(
        self,
        protocol_version: int,
        client_capabilities: Any | None = None,
        client_info: Any | None = None,
        **kwargs: Any,
    ) -> InitializeResponse:
        """

        Advertise config-option support the upstream proxy leaves unset.

        """
        client_capabilities = client_capabilities.model_copy(
            update={
                "session": ClientSessionCapabilities(
                    configOptions=SessionConfigOptionsCapabilities(
                        boolean=BooleanConfigOptionCapabilities(),
                    ),
                ),
            },
        )
        return await super().initialize(
            protocol_version,
            client_capabilities=client_capabilities,
            client_info=client_info,
            **kwargs,
        )
