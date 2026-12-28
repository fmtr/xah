from dataclasses import dataclass

from pydantic_deep import Skill as UpstreamSkill

from corio import Path


@dataclass(kw_only=True)
class Skill(UpstreamSkill):
    """

    One skill entry in the catalogue, with its content and location.

    """

    root: Path | None = None

    @property
    def id(self) -> str:
        """

        Skill identifier, relative to the catalogue root when known.

        """
        if self.root is None:
            return self.name
        return Path(self.uri).relative_to(self.root).as_posix()
