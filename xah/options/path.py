from __future__ import annotations

import os
from typing import TYPE_CHECKING, ClassVar, Self

from acp.schema import SessionConfigSelectOption
from pydantic import Field
from corio import Path, strings
from corio.paths import PackagePaths
from xah.options import base as options

if TYPE_CHECKING:
    from xah.harness.deps import HarnessAgentDeps


class SelectPath(options.Select):
    """

    A select option holding one directory available to the tools.

    """

    DEFAULT: ClassVar[str] = "."
    PERMISSION: ClassVar[str]
    cwd: Path

    @classmethod
    def from_cwd(
        cls,
        name: str | None = None,
        *,
        cwd: Path,
        value: str | None = None,
        description: str = "Directory available to tools.",
    ) -> Self:
        """

        Offer every directory below the working directory as a selectable root.

        """
        directories = []
        for current, child_directories, _files in os.walk(cwd):
            child_directories[:] = [
                child
                for child in child_directories
                if not child.startswith(".")
                and child not in {"__pycache__", "node_modules"}
            ]
            current_path = Path(current)
            directories.extend(
                (current_path / child).relative_to(cwd).as_posix()
                for child in child_directories
            )

        values = [
            "/",
            PackagePaths.dev_repo.as_posix(),
            ".",
            *sorted(directories, key=str.casefold),
        ]
        return cls.from_values(
            name=name,
            values=values,
            value=cls.DEFAULT if value is None else value,
            description=description,
            cwd=cwd.resolve(),
        )

    delegation: tuple[SelectPath, Path] | None = Field(default=None, exclude=True, repr=False)

    def delegate(self, parent: SelectPath, root: Path) -> None:
        """

        Restrict this option to a directory granted by a parent option.

        """
        self.delegation = parent, root
        self.current_value = str(root)
        self.options = [SessionConfigSelectOption(name=str(root), value=str(root))]

    @property
    def value(self) -> Path:
        """

        The selected directory, checked against any delegated grant.

        """
        root = (self.cwd / self.current_value).resolve()
        if self.delegation is None:
            return root
        parent, grant = self.delegation
        if not root.is_relative_to(grant) or not root.is_relative_to(parent.value):
            raise ValueError(f'{root} is outside the delegated {self.name} permission')
        return root

    def notify(self, deps: HarnessAgentDeps) -> None:
        """

        Announce the directory permission to the model.

        """
        deps.feedback.notify(strings.trim(self.PERMISSION.format(value=self.value)), key=self.id)

    def after_compress(self, deps: HarnessAgentDeps) -> None:
        """

        Re-announce the permission after compaction dropped it.

        """
        self.notify(deps)


class PathCwd(SelectPath):
    """

    The session's working directory option.

    """

    VISIBLE = False
    PERMISSION = """
        ## Working Directory
        The current working directory/repo is "{value}".
    """


class PathRead(SelectPath):
    """

    The directory the session may read.

    """

    PERMISSION = """
        ## Read Access
        You have read access to "{value}".
    """


class PathWrite(SelectPath):
    """

    The directory the session may write.

    """

    PERMISSION = """
        ## Write Access
        You have write access to "{value}".
    """

    def set_value(self, value: str, deps: HarnessAgentDeps) -> bool:
        """

        Set the write root, narrowing the read root to match when it is contained.

        """
        if not super().set_value(value, deps):
            return False
        read = deps.options.cls[deps.PathRead]
        if read.value.is_relative_to(self.value):
            read.set_value(value, deps)
        return True
