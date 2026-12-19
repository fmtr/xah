from corio import strings

from xah.instructions.base import Instruction
from xah.options.path import PathCwd, PathRead, PathWrite


class Paths(Instruction):
    async def run(self) -> str:
        return self.render(self.ctx)

    @staticmethod
    def render(ctx) -> str:
        options = ctx.deps.options.cls
        cwd = options[PathCwd].value
        read = options[PathRead].value
        write = options[PathWrite].value
        return strings.trim(
            f"""
            # Filesystem Permissions
            
            The current working directory/repo is "{cwd}".
            You have read access to "{read}".
            You have write access to "{write}".
            """
        )
