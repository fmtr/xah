import shutil
from functools import cached_property
from typing import Any, ClassVar, Self

from pydantic_acp import host

from acpremote import TransportOptions
from cached_classproperty import cached_classproperty
from pydantic import NonNegativeInt, SecretStr, field_validator
from corio.iterator import ilist
from xah.options.profile import Profile
from pydantic_settings import CliImplicitFlag, CliSubCommand

from corio import Path, PackagePaths, dm, env, sets
from corio.logs import logger

from xah.paths import paths
from xah.toolsets.gw.settings import GoogleWorkspace
from xah.toolsets.ha.settings import HomeAssistant
from xah.toolsets.trello.settings import Trello


DEFAULT_VENV = Path('.venv')


class PathAgent(dm.Base):
    """

    Where one agent keeps its home, session, instruction and skill files.

    """

    paths: ClassVar[PackagePaths] = paths
    home: Path | None = None
    venv: Path = DEFAULT_VENV
    agents_dir: str = ".agents"
    agents_name: str = "AGENTS.md"
    skills_dir: str = "skills"
    agents: Path | None = None
    secrets: list[str] = ["**/.env"]

    def model_post_init(self, __context: Any) -> None:
        """

        Resolve the agent home, creating it when missing.

        """
        self.home = (self.home or Path(f"~/.{self.paths.name}")).expanduser()
        if not self.home.exists():
            logger.warning(f"Creating missing agent home directory: {self.home}")
            self.home.mkdir(parents=True)
        self.agents = self.agents or self.home / self.agents_dir

    @cached_property
    def skills(self) -> Path:
        """

        Directory holding skill definitions.

        """
        return self.agents / self.skills_dir

    @cached_property
    def sessions(self) -> Path:
        """

        Directory holding stored conversation sessions.

        """
        return self.home / "sessions"


class Acp(sets.SubCommand):
    """

    Connect to a remote `xah` agent over ACP transport settings.

    """

    url: str

    async def run(self) -> None:
        """

        Proxy a remote xah agent over the local ACP stdio pair.

        """
        from xah.server.acp.proxy import Proxy
        from acp import run_agent

        agent = Proxy(
            url=self.url,
            options=TransportOptions(host_ownership="client_passthrough"),
        )
        await run_agent(agent)


class Connection(dm.Base):
    """

    Shared connection behaviour for model providers.

    """

    retries: NonNegativeInt = 5


class OpenAI(dm.Base):
    """

    Credentials and endpoint for the hosted OpenAI API.

    """

    api_key: SecretStr | None = None
    base_url: str | None = None


class ChatGPT(dm.Base):
    """

    ChatGPT authentication settings; relative credential paths use the agent home.

    """

    callback_port: int | None = None
    callback_timeout: int = 300
    credentials_path: Path = Path("chatgpt/credentials.json")


class Providers(dm.Base):
    """

    Settings for each model provider.

    """

    connection: Connection = Connection()
    openai: OpenAI = OpenAI()
    chatgpt: ChatGPT = ChatGPT()


class Settings(sets.Base, cli_parse_args=True):
    """

    Root settings for the harness, its providers and its agent paths.

    """

    paths = paths
    acp: CliSubCommand[Acp]
    stdio: CliImplicitFlag[bool] = False
    providers: Providers = Providers()
    ha: HomeAssistant = HomeAssistant()
    trello: Trello = Trello()
    google_workspace: GoogleWorkspace = GoogleWorkspace()
    path: PathAgent = PathAgent()
    profiles: ilist[Profile] = []
    port: int | None = None
    host: str = "localhost"
    is_stacktrace_private_default: bool = True
    shell: Path = Path(shutil.which("bash") or env.get("SHELL", "/bin/sh"))

    @field_validator('profiles', mode='before')
    @classmethod
    def load_profiles(cls, profiles: Any) -> Any:
        """

        Accept a mapping of profile names as well as a list.

        """
        if isinstance(profiles, dict):
            return [Profile(name=name, options=options) for name, options in profiles.items()]
        return profiles

    def model_post_init(self, __context: Any) -> None:
        """

        Default the service port from the package metadata and build mode.

        """
        self.port = self.port or self.paths.metadata.port + 8000 + (int(paths.is_dev) * 1000)

    @cached_classproperty
    def path_agent_type(self) -> type[PathAgent]:
        """

        PathAgent class that subclasses replace for one package.

        """
        return PathAgent

    @classmethod
    def subclass(cls, paths: PackagePaths) -> type[Self]:
        """

        Build a settings variant bound to one package's paths.

        """
        package_paths = paths

        class PackagePath(cls.path_agent_type):
            """

            Agent paths bound to one package.

            """

            paths = package_paths

        class Settings(super().subclass(paths=package_paths)):
            """

            Settings variant whose agent paths use this package.

            """

            path: PackagePath = PackagePath()

        return Settings
