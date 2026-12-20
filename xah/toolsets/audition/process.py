import asyncio
import os
import signal
from contextlib import suppress
from dataclasses import dataclass
from uuid import uuid4

from corio import Path

from xah.server.acp.local import LocalEnv, LocalRun
from xah.settings import DEFAULT_VENV


@dataclass
class Target:
    project: Path
    template: Path | None = None
    module: str | None = None
    venv: Path = DEFAULT_VENV

    @property
    def bin(self):
        return self.project / self.venv / 'bin'

    @property
    def arguments(self):
        if self.module:
            return ['-m', self.module]
        metadata = (self.project / 'pyproject.toml').read_data()['project']
        name = metadata['name']
        if name not in metadata['scripts'] or '/' in name:
            raise ValueError('Expected a project script named after the project')
        return [self.bin / name]

    @property
    def environment(self):
        environment = os.environ.copy()
        environment.pop('PYTHONPATH', None)
        environment['VIRTUAL_ENV'] = str(self.bin.parent)
        environment['PATH'] = os.pathsep.join((str(self.bin), environment['PATH']))
        return environment


class Application:
    def __init__(self, root: Path, target: Target):
        self.target = target
        self.id = 'a' + uuid4().hex[:10]
        self.directory = root / self.id
        self.local = LocalRun(self.directory)
        self.workspace = self.local.workspace
        self.log = self.directory / 'server.log'
        self.process: asyncio.subprocess.Process | None = None

    async def start(self) -> str:
        self.directory.mkdir(mode=0o700, parents=True)
        self.workspace.mkdir(mode=0o700)
        if self.target.template:
            await asyncio.to_thread(self.local.copy, self.target.template, self.workspace)
        environment = self.target.environment
        environment[LocalEnv.RUN_DIR] = str(self.directory)
        with self.log.open('wb') as log:
            self.process = await asyncio.create_subprocess_exec(
                self.target.bin / 'python', *self.target.arguments,
                cwd=self.target.project, env=environment, stdin=asyncio.subprocess.PIPE,
                stdout=log, stderr=log, start_new_session=True,
            )
        while not self.local.port.exists():
            if self.process.returncode is not None:
                raise RuntimeError(f'Exited with code {self.process.returncode}')
            await asyncio.sleep(0.05)
        port = int(self.local.port.read_text())
        return f'ws://127.0.0.1:{port}/acp/ws'

    async def stop(self):
        if not self.process:
            return
        with suppress(ProcessLookupError):
            os.killpg(self.process.pid, signal.SIGTERM)
        try:
            with suppress(TimeoutError):
                await asyncio.wait_for(self.process.wait(), 5)
        finally:
            with suppress(ProcessLookupError):
                os.killpg(self.process.pid, signal.SIGKILL)
            await self.process.wait()
            self.process.stdin.close()
