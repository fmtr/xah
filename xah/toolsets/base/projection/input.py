from dataclasses import dataclass
from pathlib import Path


@dataclass
class ProjectionRequestInput:
    """

    The tool-call context used when projecting a request.

    """

    tool_cls: type
    toolset_cls: type
    raw_input: object
    cwd: Path | None

    @property
    def tool_name(self) -> str:
        """

        Registered name of the tool being projected.

        """
        return self.toolset_cls.get_name(self.tool_cls)
