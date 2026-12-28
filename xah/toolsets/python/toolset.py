from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING

from corio import Path
from corio.iterator import ilist
from xah.class_collections import classes
from xah.settings import DEFAULT_VENV
from xah.options import base as options
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset

if TYPE_CHECKING:
    from xah.toolsets.python.analysis import AnalysisEnvironment


class Python(Toolset):
    """

    Python execution, package management, and test tools.

    """

    POLICY = options.Policy.Policies.AUTO

    @cached_property
    def environments(self) -> ilist[AnalysisEnvironment]:
        """

        Jedi environments cached per virtualenv.

        """
        return ilist()

    def venv_error(self, venv: Path, *, missing: bool) -> str:
        """

        Message for a missing or broken project environment.

        """
        if missing:
            return f'Missing environment at {venv}. Create it before retrying.'
        return f'Broken environment at {venv}. Remove it and recreate it.'

    def analysis_environment(self, project: Path) -> AnalysisEnvironment:
        """

        Cached Jedi environment for the project's virtualenv.

        """
        from xah.toolsets.python.analysis import AnalysisEnvironment

        venv = project / DEFAULT_VENV
        environment = self.environments.venv.get(venv)
        if environment is None:
            environment = AnalysisEnvironment(venv)
            self.environments.append(environment)
        return environment

    @classes
    def Tools(cls) -> list[type[Tool]]:
        """

        Python tools exposed by this toolset.

        """
        from xah.toolsets.python.definition import Definition
        from xah.toolsets.python.inspect import Inspect
        from xah.toolsets.python.references import References
        from xah.toolsets.python.run import Run
        from xah.toolsets.python.repl import REPL
        from xah.toolsets.python.symbols import Symbols
        from xah.toolsets.python.test import Test

        return [Run, REPL, Inspect, Definition, Symbols, References, Test]
