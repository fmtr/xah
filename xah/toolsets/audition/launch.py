from typing import Annotated

from corio import Path, strings
from pydantic import Field
from pydantic_ai import ModelRetry

from xah.server.acp.client import Options
from xah.toolsets.audition.controller import Controller
from xah.toolsets.audition.output import AuditionOutput
from xah.toolsets.base.input import Input
from xah.toolsets.audition.process import Target
from xah.toolsets.base.tool import Tool
from xah.toolsets.fs.permissions import Permissions


class LaunchInput(Input):
    project: Annotated[Path, Permissions(Permissions.Read)]
    workspace_template: Path | None = None
    options: Options = Field(default_factory=dict)

    @property
    def title(self):
        name = self.project.name or str(self.project)
        project = self.inline_code(name)
        return f'Launch audition for {project}'

    @property
    def content(self):
        template = self.workspace_template or 'Empty workspace'
        text = strings.trim(f"""
            Project: {self.project}
            Template: {template}
        """)
        return [self.content_block(self.code_block(text))]


class Launch(Tool, LaunchInput):
    """

    Launch a trusted ACP project directory in a fresh process. Copy workspace_template and
    use its instructions if present, otherwise copy the project's. Returns id, workspace and
    ACP choices. Not a sandbox. No prompt is sent.

    """

    async def run(self):
        template = None
        if self.workspace_template:
            template = self.resolve(self.workspace_template, Permissions(Permissions.Read))
        root = self.resolve(self.ctx.deps.auditions_dir, Permissions(Permissions.Write))
        target = Target(self.project, template, venv=self.ctx.deps.settings.path.venv)
        controller = Controller(root, target)
        try:
            await controller.launch(self.options)
        except Exception as error:
            raise ModelRetry(f'{error!r}; see {controller.app.log}') from error
        self.toolset.runs[controller.app.id] = controller
        result = dict(**controller.identity, options=controller.configuration)
        settings = AuditionOutput.settings(result['options'])
        evidence = AuditionOutput.evidence(result)
        details = strings.trim(evidence, settings)
        outcome = f'{controller.app.id} · {controller.status}'
        return AuditionOutput(result=result, outcome=outcome, details=details)
