from acp.schema import ContentToolCallContent, TextContentBlock, ToolCallProgress, ToolCallStart, ToolCallUpdate


class ToolPayload:
    """

    Leave room for the envelope under the remote client's 1 MiB WebSocket limit.

    """

    MAX_BYTES = 900_000

    @classmethod
    def oversized(cls, call: ToolCallStart | ToolCallProgress | ToolCallUpdate) -> bool:
        payload = call.model_dump_json(by_alias=True, exclude_none=True, ensure_ascii=True)
        return len(payload) > cls.MAX_BYTES

    @classmethod
    def display[T: ToolCallStart | ToolCallProgress](cls, call: T) -> T:
        """

        Reduce only the notification, never execution arguments or permission requests.

        """
        if not cls.oversized(call):
            return call
        message = TextContentBlock(type='text', text='Tool details omitted: too large for ACP display.')
        return call.model_copy(update={
            'title': (call.title or 'Tool call')[:200],
            'content': [ContentToolCallContent(type='content', content=message)],
            'raw_input': None,
            'raw_output': None,
            'locations': [],
        })
