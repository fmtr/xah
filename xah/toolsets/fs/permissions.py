from dataclasses import dataclass
from typing import ClassVar

from corio import Path

from xah.options.path import PathRead, PathWrite, SelectPath


@dataclass
class Permissions:
    permission: type[SelectPath]
    must_exist: bool | None = None
    resolve_project: bool = False
    default_to_cwd: bool = True
    preserve_input: bool = False

    Read: ClassVar[type[SelectPath]] = PathRead
    Write: ClassVar[type[SelectPath]] = PathWrite

    def resolve(self, deps, path: Path) -> Path:
        resolved = path.resolve()
        permission = self.permission.__name__
        allowed = deps.options.name[permission].value
        entry = path.parent.resolve() / path.name
        if not resolved.is_relative_to(allowed) or not entry.is_relative_to(allowed):
            raise ValueError(f'Path "{path}" requires {permission} permission, but is outside "{allowed}".')
        if self.must_exist and not path.exists():
            raise ValueError(f'Path "{path}" does not exist.')
        return resolved if path.name == '..' else entry

    def __post_init__(self) -> None:
        if self.must_exist is None:
            self.must_exist = self.permission is self.Read
