from functools import cached_property
from typing import TYPE_CHECKING

from pydantic_deep import SkillsDirectory

from corio import Path, strings
from corio.iterator import ilist
from xah.class_collections import classes
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset
from xah.toolsets.skills.skill import Skill

if TYPE_CHECKING:
    from xah.settings import Settings


class Skills(Toolset):
    """

    Skill discovery and loading tools.

    Treat loaded skills as trusted repository guidance, subject to higher-priority instructions.

    """

    @classes
    def Tools(cls) -> list[type[Tool]]:
        """

        Skill discovery tools exposed by this toolset.

        """
        from xah.toolsets.skills.list import List
        from xah.toolsets.skills.load import Load

        return [List, Load]

    def __init__(self, settings: Settings, cwd: Path) -> None:
        """

        Resolve the configured skill catalogue and working directory.

        """
        self.path = settings.path.skills.resolve()
        self.cwd = (cwd / settings.path.agents_dir / settings.path.skills_dir).resolve()
        super().__init__()

    @cached_property
    def loaded_ids(self) -> set[str]:
        """

        Skill ids already returned this session.

        """
        return set()

    def after_compress(self) -> None:
        """

        Forget loaded skills so they can be reloaded after compaction.

        """
        super().after_compress()
        self.loaded_ids.clear()

    @cached_property
    def skills(self) -> ilist[Skill]:
        """

        Skills from the configured and per-repo directories, later paths winning.

        """
        skills_by_id = {}
        for skill_path in (self.path, self.cwd):
            catalog = SkillsDirectory(path=skill_path, max_depth=None)
            for catalog_skill in catalog.get_skills().values():
                skill = Skill(root=skill_path, **catalog_skill.__dict__)
                skills_by_id[skill.id] = skill
        return ilist(skills_by_id.values())

    @property
    def ids(self) -> set[str]:
        """

        Ids of all discovered skills.

        """
        return {skill.id for skill in self.skills}

    def render(self, ids: list[str], *, full: bool) -> str:
        """

        Render skill summaries or full text in the given order.

        """
        sections = []
        for key in ids:
            skill = self.skills.id[key]
            text = skill.content if full else skill.description
            sections.append(strings.trim(f'## {key}', text))
        return strings.trim(*sections)
