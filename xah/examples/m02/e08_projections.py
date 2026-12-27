from acp.schema import FileEditToolCallContent
from pydantic import Field

from xah import Exposed, Harness, Toolset, classes
from xah.toolsets.base.input import Input
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Tool


class PreviewInput(Input):
    before: str = Field(description='Original release note text.')  # (1)!
    after: str = Field(description='Proposed replacement text.')

    @property
    def title(self):
        return 'Preview release note edit'  # (2)!

    @property
    def content(self):
        proposal = self.code_block(self.after, language='text')
        return [self.content_block(proposal)]  # (3)!


class PreviewOutput(Output):
    changed: Exposed[bool]  # (4)!

    @property
    def summary(self) -> Exposed[str]:
        if self.changed:
            return 'The preview differs from the original. No file was changed.'
        return 'The preview matches the original. No file was changed.'  # (5)!

    @property
    def title(self):
        return f'{self.request.tool_name}: preview ready'  # (6)!

    @property
    def content(self):
        proposed = self.request.input  # (7)!
        location = self.tool_location('release-notes.txt')
        diff = FileEditToolCallContent(
            type='diff',
            path=location.path,
            old_text=proposed.before,
            new_text=proposed.after,
        )
        return [self.content_block('Preview only. No file was changed.'), diff]


class PreviewEdit(Tool, PreviewInput):
    """

    Compare two versions of a release note without writing a file.

    """

    async def run(self) -> PreviewOutput:
        return PreviewOutput(changed=self.before != self.after)


class ReleaseNotes(Toolset):
    @classes
    def Tools(cls):
        return [PreviewEdit]


class PreviewWorkshop(Harness):
    instructions = 'Use the preview tool to compare the supplied release note versions.'

    @classes
    def Toolsets(cls):
        return [ReleaseNotes]


if __name__ == '__main__':
    PreviewWorkshop.launch()
