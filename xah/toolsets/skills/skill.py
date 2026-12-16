from dataclasses import dataclass

from pydantic_deep import Skill as UpstreamSkill

from corio import Path


@dataclass(kw_only=True)
class Skill(UpstreamSkill):
    root: Path | None = None

    @property
    def id(self) -> str:
        if self.root is None:
            return self.name
        return Path(self.uri).relative_to(self.root).as_posix()
