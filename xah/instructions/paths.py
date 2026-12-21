from corio import strings

from xah.instructions.base import Instruction
from xah.options.path import PathCwd, PathRead, PathWrite


class Paths(Instruction):
    async def run(self) -> str:
        return self.render(self.ctx)

    @staticmethod
    def render(ctx) -> str:
        options = ctx.deps.options.name
        cwd = options[PathCwd.__name__].value
        read = options[PathRead.__name__].value
        write = options[PathWrite.__name__].value
        return strings.trim(
            f"""
            # Filesystem Permissions
            
            The current working directory/repo is "{cwd}".
            You have read access to "{read}".
            You have write access to "{write}".
            """
        )
