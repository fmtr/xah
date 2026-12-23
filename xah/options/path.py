import os
from typing import ClassVar

from acp.schema import SessionConfigSelectOption
from pydantic import Field
from corio import Path
from xah.options import base as options
from corio.paths import PackagePaths


class SelectPath(options.Select):
    DEFAULT: ClassVar[str] = "."
    cwd: Path

    @classmethod
    def from_cwd(
        cls,
        name: str | None = None,
        *,
        cwd: Path,
        value: str | None = None,
        description: str = "Directory available to tools.",
    ):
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

    def delegate(self, parent: SelectPath, root: Path):
        self.delegation = parent, root
        self.current_value = str(root)
        self.options = [SessionConfigSelectOption(name=str(root), value=str(root))]

    @property
    def value(self) -> Path:
        root = (self.cwd / self.current_value).resolve()
        if self.delegation is None:
            return root
        parent, grant = self.delegation
        if not root.is_relative_to(grant) or not root.is_relative_to(parent.value):
            raise ValueError(f'{root} is outside the delegated {self.name} permission')
        return root


class PathCwd(SelectPath):
    VISIBLE = False


class PathRead(SelectPath):
    pass


class PathWrite(SelectPath):
    def set_value(self, value: str, deps) -> bool:
        if not super().set_value(value, deps):
            return False
        read = deps.options.cls[deps.PathRead]
        if read.value.is_relative_to(self.value):
            read.set_value(value, deps)
        return True
