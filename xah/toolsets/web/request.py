from __future__ import annotations

import json
from http import HTTPStatus
from email.message import Message
from enum import StrEnum, auto
from typing import TYPE_CHECKING, Annotated, Any
from urllib.parse import urlencode

import httpx
from pydantic import Field

from corio import Constants, dm, https
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds
from xah.toolsets.web.base import WebTool
from xah.toolsets.web.toolset import Web

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]


class Method(StrEnum):
    """

    HTTP methods supported by the request tool.

    """

    def _generate_next_value_(
        name: str,
        start: int,
        count: int,
        last_values: list[Any],
    ) -> str:
        """

        Use each member name as its own HTTP method value.

        """
        return name

    DELETE = auto()
    GET = auto()
    HEAD = auto()
    OPTIONS = auto()
    PATCH = auto()
    POST = auto()
    PUT = auto()


class ContentType(StrEnum):
    """

    Content types with special handling in the request tool.

    """

    HEADER = "Content-Type"
    HEADER_LOW = HEADER.lower()
    JSON = "application/json"
    FORM_URLENCODED = "application/x-www-form-urlencoded"

    @classmethod
    def parse(cls, header: str | None) -> str:
        """

        Media type extracted from a raw Content-Type header.

        """
        if header is None:
            return ""

        message = Message()
        message[cls.HEADER] = header
        return message.get_content_type()


class Response(Output):
    """

    The useful parts of an HTTP response returned to the model.

    """

    status_code: Exposed[int] = Field(description="The HTTP response status code.")
    headers: Exposed[dict[str, str]] = Field(description="The HTTP response headers.")
    body: Exposed[JsonValue] = Field(description="The response body as text or JSON data.")

    @property
    def title(self) -> str:
        """

        Request title extended with the response status phrase.

        """
        phrase = HTTPStatus(self.status_code).phrase
        return f"{self.request.input.title} {Constants.ARROW_RIGHT} {phrase}"


class Input(InputBase):
    """

    HTTP options shared by the request tools: method, body, headers, parameters and timeout.

    """

    method: Annotated[
        Method,
        Field(description="The HTTP method to use."),
    ] = Method.GET
    body: Annotated[
        str | dict | None,
        Field(description=f"Optional request body. Structured data is serialized from the {ContentType.HEADER} header."),
    ] = None
    include_headers: Annotated[
        bool,
        Field(description="Whether to include response headers."),
    ] = True
    params: Annotated[
        dict[str, str],
        Field(description="Optional URL query parameters."),
    ] = Field(default_factory=dict)
    timeout: Annotated[
        float,
        Field(gt=0, description="Timeout in seconds per network operation, not a total deadline."),
    ] = https.AsyncClient.TIMEOUT
    retries: Annotated[
        int,
        Field(ge=0, description="Maximum additional attempts for transient failures on GET, HEAD, OPTIONS, PUT and DELETE."),
    ] = 0
    follow_redirects: Annotated[
        bool,
        Field(description="Whether to follow HTTP redirects."),
    ] = True


class RequestBase(WebTool, Input):
    """

    Shared request fields and execution for HTTP API tools.

    """

    KIND = Kinds.FETCH

    @property
    def request_url(self) -> str:
        """

        Absolute URL the request is sent to.

        """
        raise NotImplementedError

    @property
    def request_headers(self) -> dict[str, str]:
        """

        Headers sent with the request.

        """
        raise NotImplementedError

    @property
    def serialized_body(self) -> str | None:
        """

        Request body encoded for the negotiated content type.

        """
        if self.body is None or isinstance(self.body, str):
            return self.body

        if self.request_content_type == ContentType.FORM_URLENCODED:
            return urlencode(self.body)

        return json.dumps(self.body)

    @property
    def request_content_type(self) -> str:
        """

        Content type declared by the request headers.

        """
        headers = httpx.Headers(self.request_headers)
        header = headers.get(ContentType.HEADER_LOW)
        if header is None:
            return ContentType.JSON

        return ContentType.parse(header)

    def error_detail(self, error: Exception) -> str:
        """

        Failure detail naming the method and timeout.

        """
        detail = super().error_detail(error)
        if isinstance(error, (TimeoutError, httpx.TimeoutException)):
            detail = f"{detail} (network timeout: {self.timeout:g}s)"
        return f"{self.method} {detail}"

    async def run(self) -> Response:
        """

        Send the request and project the useful response parts.

        """
        try:
            async with https.AsyncClient(timeout=self.timeout, retries=self.retries) as client:
                response = await client.request(
                    method=self.method,
                    url=self.request_url,
                    headers=self.request_headers,
                    content=self.serialized_body,
                    params=self.params,
                    follow_redirects=self.follow_redirects,
                )
        except Exception as error:
            self.fail(error)

        response_headers = httpx.Headers(response.headers)
        response_content_type = response_headers.get(ContentType.HEADER_LOW, "")
        response_media_type = ContentType.parse(response_content_type)

        response_text = response.text
        body: JsonValue = response_text
        is_json = response_media_type == ContentType.JSON or response_media_type.endswith("+json")
        if is_json and response_text:
            body = json.loads(response_text)

        headers = dict(response_headers)
        if not self.include_headers:
            headers = {}

        return Response(
            status_code=response.status_code,
            headers=headers,
            body=body,
        )


class RequestInput(Input):
    """

    Request options addressed by an absolute URL.

    """

    url: str = Field(description="The URL to request.")
    headers: dict[str, str] = Field(default_factory=dict, description="Request headers.")

    @property
    def title(self) -> str:
        """

        Title naming the method and previewing the URL.

        """
        return f"{self.request.tool_name} **{self.method}** `{self.preview(self.url, limit=80)}`"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        The full method and URL.

        """
        return [self.content_block(f"{self.method} {self.url}")]


class EndpointInput(Input):
    """

    Input base for requests addressed by a relative endpoint.

    """

    endpoint: str

    @property
    def title(self) -> str:
        """

        Title naming the method and previewing the endpoint.

        """
        return f"{self.request.tool_name} **{self.method}** `{self.preview(self.endpoint, limit=80)}`"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        The full method and endpoint.

        """
        return [self.content_block(f"{self.method} {self.endpoint}")]


class Request(RequestInput, RequestBase[Web]):
    """

    Make an HTTP request for API calls, testing, and basic un-rendered web or
    HTML calls. Do not use this tool for general web browsing, search, or
    research; use the other web tools instead.

    """

    @property
    def request_url(self) -> str:
        """

        The requested absolute URL.

        """
        return self.url

    @property
    def request_headers(self) -> dict[str, str]:
        """

        Headers supplied by the caller.

        """
        return self.headers
