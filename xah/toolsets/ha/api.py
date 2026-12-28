from typing import Annotated, ClassVar

from pydantic import Field
from pydantic_ai import ModelRetry
from xah.toolsets.web.request import EndpointInput, RequestBase, Response

from xah.toolsets.ha.settings import HomeAssistant
from xah.toolsets.ha.toolset import HomeAssistant as HomeAssistantToolset


class Input(EndpointInput):
    """

    Home Assistant API endpoint path and whether headers are returned.

    """

    endpoint: Annotated[
        str,
        Field(description="The path of the endpoint to call."),
    ]
    include_headers: Annotated[
        bool,
        Field(description="Whether to include response headers."),
    ] = False


class Api(Input, RequestBase[HomeAssistantToolset]):
    """

    Call the configured Home Assistant REST API. Use this for Home Assistant
    API operations, not for general web browsing, search, or research.
    Provide the endpoint as a relative path such as `/api/states`.

    """

    HTTP_MESSAGE: ClassVar[str] = "The endpoint must be a relative path, starting with `api/`. Do not provide the Home Assistant base URL."

    async def run(self) -> Response:
        """

        Reject absolute URLs, then perform the API request.

        """
        if not self.endpoint.lstrip("/").startswith("api/"):
            raise ModelRetry(self.HTTP_MESSAGE)

        return await super().run()

    @property
    def settings(self) -> HomeAssistant:
        """

        Home Assistant connection settings for the run.

        """
        return self.ctx.deps.settings.ha

    @property
    def request_url(self) -> str:
        """

        Full URL for the requested endpoint path.

        """
        return f"{self.settings.url.rstrip('/')}/{self.endpoint.lstrip('/')}"

    @property
    def request_headers(self) -> dict[str, str]:
        """

        Bearer-token JSON headers for the API call.

        """
        return {
            "Authorization": f"Bearer {self.settings.token.get_secret_value()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
