import asyncio
import os
import shutil
import signal
import sys
from dataclasses import dataclass
from enum import StrEnum

from corio import Path, env


class LocalEnv(StrEnum):
    RUN_DIR = 'XAH_RUN_DIR'


@dataclass(frozen=True)
class LocalRun:
    directory: Path

    @property
    def workspace(self):
        return self.directory / 'workspace'

    @property
    def sessions(self):
        return self.directory / 'sessions'

    @property
    def port(self):
        return self.directory / 'port'

    def copy(self, source: Path, destination: Path):
        if destination.is_relative_to(source):
            raise ValueError('Template must not contain the run directory')
        if source.is_symlink() or any(path.is_symlink() for path in source.rglob('*')):
            raise ValueError('Use a template and instructions without symlinks')
        shutil.copytree(source, destination, symlinks=True, dirs_exist_ok=True)

    def prepare_instructions(self, agents_dir: str):
        source = Path.cwd() / agents_dir
        destination = self.workspace / agents_dir
        if source.exists() and not destination.exists():
            self.copy(source, destination)

    def ready(self, port: int):
        pending = self.port.with_suffix('.tmp')
        pending.write_text(str(port))
        pending.replace(self.port)
        asyncio.get_running_loop().add_reader(sys.stdin, self.parent_closed)

    def parent_closed(self):
        if not sys.stdin.buffer.read(1):
            asyncio.get_running_loop().remove_reader(sys.stdin)
            if os.getpgrp() == os.getpid():
                os.killpg(os.getpid(), signal.SIGTERM)
            else:
                signal.raise_signal(signal.SIGTERM)


_directory = env.get(LocalEnv.RUN_DIR, default='')
local_run = LocalRun(Path(_directory)) if _directory else None
