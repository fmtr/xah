import importlib
import warnings

from pydantic.warnings import ArbitraryTypeWarning

from corio import Path, sets

import xah.settings as settings_module
from xah.paths import paths
from xah.settings import Acp, ChatGPT, PathAgent, Providers, Settings


def test_path_defaults_and_directories(tmp_path):
    home = Path(tmp_path) / ".workspace"
    path = PathAgent(home=home)

    assert path.home == home
    assert path.agents_dir == ".agents"
    assert path.agents_name == "AGENTS.md"
    assert path.skills_dir == "skills"
    assert path.secrets == ["**/.env"]
    assert path.agents == home / ".agents"
    assert path.skills == home / ".agents" / "skills"
    assert path.sessions == home / "sessions"
    assert home.exists()


def test_path_home_expands_user(tmp_path):
    path = PathAgent(home=Path("~/.workspace"))

    assert path.home == Path.home() / ".workspace"


def test_path_home_default_uses_subclass_package_name(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))

    class WorkspacePaths:
        name = "workspace"

    class WorkspacePathAgent(PathAgent):
        paths = WorkspacePaths()

    path = WorkspacePathAgent()

    assert path.home == tmp_path / ".workspace"


def test_chatgpt_settings_are_configurable(tmp_path):
    home = Path(tmp_path) / ".workspace"
    credentials_path = Path("private/session.data")
    settings = Settings(
        _cli_parse_args=False,
        path=PathAgent(home=home),
        providers=Providers(chatgpt=ChatGPT(
            callback_port=4123,
            callback_timeout=67,
            credentials_path=credentials_path,
        )),
    )
    assert settings.providers.chatgpt.callback_port == 4123
    assert settings.providers.chatgpt.callback_timeout == 67
    assert settings.providers.chatgpt.credentials_path == credentials_path


def test_acp_implements_corio_subcommand_contract():
    assert issubclass(Acp, sets.SubCommand)


def test_settings_uses_xah_paths_and_environment_prefix():
    assert Settings.paths is paths
    assert Settings.get_env_prefix() == "XAH__"


def test_stacktrace_privacy_defaults_to_private(monkeypatch):
    monkeypatch.delenv("XAH__IS_STACKTRACE_PRIVATE_DEFAULT", raising=False)

    settings = Settings(_cli_parse_args=False)

    assert settings.is_stacktrace_private_default is True


def test_stacktrace_privacy_can_be_set_from_the_environment(monkeypatch):
    monkeypatch.setenv("XAH__IS_STACKTRACE_PRIVATE_DEFAULT", "false")

    settings = Settings(_cli_parse_args=False)

    assert settings.is_stacktrace_private_default is False


def test_provider_settings_are_loaded_from_the_environment(monkeypatch):
    monkeypatch.setenv("XAH__PROVIDERS__OPENAI__API_KEY", "test-token")
    monkeypatch.setenv("XAH__PROVIDERS__CONNECTION__RETRIES", "3")
    settings = Settings(_cli_parse_args=False)

    assert settings.providers.openai.api_key.get_secret_value() == "test-token"
    assert str(settings.providers.openai.api_key) == "**********"
    assert settings.providers.connection.retries == 3


def test_settings_path_annotation_does_not_emit_arbitrary_type_warning():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ArbitraryTypeWarning)
        importlib.reload(settings_module)

    assert not [warning for warning in caught if warning.category is ArbitraryTypeWarning]


def test_path_directories_are_settable(tmp_path):
    path = PathAgent(
        home=Path(tmp_path),
        agents_dir=".project",
        agents_name="ROOT.md",
        skills_dir="skills-dir",
        agents=Path(tmp_path) / "custom-agents",
    )

    assert path.agents_dir == ".project"
    assert path.agents_name == "ROOT.md"
    assert path.skills_dir == "skills-dir"
    assert path.agents == Path(tmp_path) / "custom-agents"
    assert path.skills == Path(tmp_path) / "custom-agents" / "skills-dir"
