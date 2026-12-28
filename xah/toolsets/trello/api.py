from typing import Annotated, ClassVar

from pydantic import Field
from pydantic_ai import ModelRetry
from xah.toolsets.web.request import EndpointInput, RequestBase, Response

from xah.toolsets.trello.settings import Trello
from xah.toolsets.trello.toolset import Trello as TrelloToolset


class Input(EndpointInput):
    """

    Relative Trello API endpoint and whether headers are returned.

    """

    endpoint: Annotated[
        str,
        Field(description="The relative Trello API endpoint to call."),
    ]
    include_headers: Annotated[
        bool,
        Field(description="Whether to include response headers."),
    ] = False


class Api(Input, RequestBase[TrelloToolset]):
    """

    Call the Trello REST API. Use a relative endpoint such as
    `1/members/me/boards`; do not provide the Trello API base URL.

    """

    HTTP_MESSAGE: ClassVar[str] = "The endpoint must be a relative path, starting with `1/`. Do not provide the Trello API base URL."

    async def run(self) -> Response:
        """

        Reject absolute endpoints, then perform the configured request.

        """
        if not self.endpoint.lstrip("/").startswith("1/"):
            raise ModelRetry(self.HTTP_MESSAGE)

        return await super().run()

    @property
    def settings(self) -> Trello:
        """

        Trello connection settings from harness settings.

        """
        return self.ctx.deps.settings.trello

    @property
    def request_url(self) -> str:
        """

        Absolute URL for the relative endpoint.

        """
        return f"{self.settings.url.rstrip('/')}/{self.endpoint.lstrip('/')}"

    @property
    def request_headers(self) -> dict[str, str]:
        """

        OAuth authorization and JSON content headers for Trello.

        """
        authorization = (
            f'OAuth oauth_consumer_key="{self.settings.key.get_secret_value()}", '
            f'oauth_token="{self.settings.token.get_secret_value()}"'
        )
        return {
            "Authorization": authorization,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
