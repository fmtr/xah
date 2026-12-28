from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING, Literal

from corio import strings
from corio.function import ccp
from corio.shell import arg, ex
from corio.shell.dsl.expression import Expression
from pydantic import Field
from xah.toolsets.python.project import ProjectInput, PythonProjectTool
from xah.toolsets.terminal.base import TerminalOutput

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class TestOutput(TerminalOutput):
    """

    Projection of the terminal running the test suite.

    """

    pass


class Input(ProjectInput):
    """

    Tests to run, output level and whether to collect coverage.

    """

    tests: list[str] = Field(default_factory=list, description="Test paths or pytest node IDs. Leave empty to run the complete suite.")
    verbosity: Literal["normal", "verbose", "quiet"] = Field(default="normal", description="Test output level.")
    coverage: bool = Field(default=False, description="Collect coverage and show missing lines.")

    @property
    def title(self) -> str:
        """

        Projected title naming the tests being run.

        """
        if not self.tests:
            return "Running Python test suite"
        test_count = strings.suffix_plural(len(self.tests), "Python test")
        return f"Running {test_count}"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Show the pytest command that will run.

        """
        command = strings.join(("pytest", *self.tests))
        return [self.content_block(self.code_block(command, language="bash"))]


class Test(PythonProjectTool, Input):
    """

    Run pytest in the selected Python project.

    """

    @property
    def env(self) -> dict[str, str]:
        """

        Add coverage options to the terminal environment when requested.

        """
        environment = super().env
        if not self.coverage:
            return environment

        coverage_options = [
            --arg.cov + ".",
            --arg.cov_report + "term-missing:skip-covered",
        ]
        coverage_settings = " ".join(str(option) for option in coverage_options)
        environment["PYTEST_ADDOPTS"] = coverage_settings
        return environment

    @ccp
    def Output(cls) -> type[TestOutput]:
        """

        Output model projecting the test terminal.

        """
        return TestOutput

    @cached_property
    def expression(self) -> Expression:
        """

        Shell expression running pytest at the chosen verbosity.

        """
        verbosity_options = {
            "normal": [],
            "verbose": [--arg.verbose],
            "quiet": [--arg.quiet],
        }
        return ex.python(
            -arg.m + "pytest",
            *verbosity_options[self.verbosity],
            *self.tests,
        )
