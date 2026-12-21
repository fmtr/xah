from dataclasses import dataclass, replace
from typing import Any

from corio import Path
from pydantic_acp.projection import CompositeProjectionMap, ToolProjection
from xah.settings import PathAgent


@dataclass(frozen=True, kw_only=True)
class HarnessProjectionMap(CompositeProjectionMap):
    paths: PathAgent

    def project_start(self, tool_name: str, *, cwd: Path | None = None, **kwargs: Any) -> ToolProjection | None:
        result = super().project_start(tool_name, cwd=cwd, **kwargs)
        return self.filter_locations(result, cwd)

    def project_progress(self, tool_name: str, *, cwd: Path | None = None, **kwargs: Any) -> ToolProjection | None:
        result = super().project_progress(tool_name, cwd=cwd, **kwargs)
        return self.filter_locations(result, cwd)

    def filter_locations(self, result: ToolProjection | None, cwd: Path | None) -> ToolProjection | None:
        if not result or not result.locations:
            return result
        # ACP clients may open every advertised location as an editor buffer.
        root = self.paths.artifacts_dir(cwd or Path.cwd()).resolve()
        visible = [loc for loc in result.locations if not Path(loc.path).is_relative_to(root)]
        return replace(result, locations=visible)
