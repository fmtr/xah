from typing import Annotated

from corio import Path
from pydantic_core import to_json

from xah.class_collections import classes
from xah.harness.base import Harness
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.subagent.base import SubagentTool, Wait


class Reader(Harness):
    instructions = 'Investigate the requested files and report evidence with paths and line numbers.'

    @classes
    def Instructions(cls):
        from xah.instructions.static import Static

        return [Static]

    @classes
    def Toolsets(cls):
        from xah.toolsets.fs.read import Read
        from xah.toolsets.fs.search import Search
        from xah.toolsets.fs.toolset import Files as FilesBase

        class Files(FilesBase):
            @classes
            def Tools(cls):
                return [Read, Search]

        return [Files]


class Start(SubagentTool):
    """

    Start a persistent read-only file investigator. Omit prompt to configure first.

    """

    Harness = Reader
    prompt: str | None = None
    read: Annotated[Path | None, Permissions(Permissions.Read, default_to_cwd=False)] = None
    wait: Wait = 5

    async def run(self):
        agent = await self.start(read=self.read)
        if self.prompt is None:
            return to_json(self.summary(agent)).decode()
        return await self.submit(agent, self.prompt, self.wait)
