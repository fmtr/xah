from functools import cached_property

from corio import Path
from corio.paths import PackagePaths


class PackagePaths(PackagePaths):
    """

    Filesystem locations the harness reads and writes.

    """

    @cached_property
    def home(self) -> Path:
        return Path("~/.agents")

    @cached_property
    def prompts(self) -> Path:
        return self.path / 'prompts'

    @cached_property
    def skills(self) -> Path:
        return self.repo / 'skills'

paths = PackagePaths()
