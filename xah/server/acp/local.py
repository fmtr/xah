import shutil
from dataclasses import dataclass

from corio import Path, env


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
    def log(self):
        return self.directory / 'server.log'

    @property
    def transcript(self):
        return self.directory / 'events.jsonl'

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


_directory = env.get(RUN_DIR, default='')
local_run = LocalRun(Path(_directory)) if _directory else None
