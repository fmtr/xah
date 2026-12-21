from __future__ import annotations

import asyncio
import gc
import weakref
import sys
from datetime import datetime, timezone
from functools import cached_property
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from cached_classproperty import cached_classproperty
from corio import Path, dt
from corio.iterator import ilist

from xah.class_collections import classes
from xah.server.acp.server import SessionAgentSource
from xah.server.acp.usage import UsageReporterRegistry
from xah.settings import PathAgent
from xah.harness.base import (
    Harness,
    HarnessAcp,
    HarnessProjectionAwareToolClassifier,
)
from xah.toolsets.utils.time import Time
from xah.toolsets.utils.toolset import Utils
from xah.instructions.agent import Agent
from xah.instructions.registry import Instructions as InstructionRegistry
from xah.instructions.paths import Paths
from xah.options.provider import ConfigOptionsProvider
from xah.options.path import PathCwd, PathRead, PathWrite
from xah.paths import paths
from xah.options import base as options
from xah.toolsets.base.input import Input
from xah.toolsets.base.tool import Kinds, Messages, Tool
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.base.toolset import Toolset as ToolsetBase, ToolsetInfo
from pydantic_acp import compose_projection_maps
from pydantic_acp.projection import (
    DefaultToolClassifier,
    HarnessCodeModeProjectionMap,
    ToolProjection,
)
from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RunUsage
from xah.toolsets.fs.toolset import Files
from xah.toolsets.fs.write import Write
from xah.toolsets.python.toolset import Python
from xah.toolsets.shell.run import Run
from xah.toolsets.shell.toolset import Shell
from xah.toolsets.skills.toolset import Skills
from xah.toolsets.todo.toolset import Todo
from xah.toolsets.terminal.status import Status
from xah.toolsets.terminal.toolset import Terminals
from xah.toolsets.utils.toolset import Utils


SETTINGS = SimpleNamespace(port=8765, path=PathAgent())


def test_toolset_activation_and_info():
    toolset = ToolsetBase()

    assert toolset.activated
    assert toolset.info == ToolsetInfo(
        name=toolset.name,
        desc=toolset.description,
        tools=[],
    )

    toolset.activated = False

    assert not toolset.activated


def test_instructions_load_agent_files_and_report_selected_paths(tmp_path):
    home = Path(tmp_path / "home")
    project = Path(tmp_path / "project")
    read_root = project / "input"
    write_root = project / "output"
    home.mkdirf()
    read_root.mkdirf()
    write_root.mkdirf()
    (home / ".agents").mkdirf()
    (project / ".agents").mkdirf()
    (home / ".agents" / "AGENTS.md").write_text("HOME-INSTRUCTION-49")
    (project / ".agents" / "AGENTS.md").write_text("PROJECT-INSTRUCTION-50")
    settings = SimpleNamespace(path=PathAgent(home=home, agents_dir=".agents"))
    ctx = SimpleNamespace(
        deps=SimpleNamespace(
            settings=settings,
            options=ilist(
                [
                    PathCwd.from_cwd(cwd=project, description="Working directory."),
                    PathRead.from_cwd(
                        cwd=project,
                        value="input",
                        description="Read path.",
                    ),
                    PathWrite.from_cwd(
                        cwd=project,
                        value="output",
                        description="Write path.",
                    ),
                ]
            ),
        ),
    )

    async def get_agent_instructions():
        return await InstructionRegistry.from_ctx(ctx, HarnessAcp, Agent)

    async def get_path_instructions():
        return await InstructionRegistry.from_ctx(ctx, HarnessAcp, Paths)

    agent_instructions = asyncio.run(get_agent_instructions())
    path_instructions = asyncio.run(get_path_instructions())

    assert "HOME-INSTRUCTION-49" in agent_instructions
    assert "PROJECT-INSTRUCTION-50" in agent_instructions
    assert str(project.resolve()) in path_instructions
    assert str(read_root.resolve()) in path_instructions
    assert str(write_root.resolve()) in path_instructions


def test_agent_instruction_ignores_missing_files(tmp_path):
    home = Path(tmp_path / "home")
    project = Path(tmp_path / "project")
    home.mkdirf()
    project.mkdirf()
    settings = SimpleNamespace(path=PathAgent(home=home, agents_dir=".agents"))
    context = SimpleNamespace(
        deps=SimpleNamespace(
            settings=settings,
            options=ilist(
                [PathCwd.from_cwd(cwd=project, description="Working directory.")]
            ),
        ),
    )

    assert asyncio.run(
        InstructionRegistry.from_ctx(context, HarnessAcp, Agent)
    ) == ""


def test_time_tool_is_registered_and_reports_local_time(monkeypatch):
    fixed_now = datetime(2026, 10, 31, 20, 21, tzinfo=timezone.utc)
    monkeypatch.setattr(dt, "now", lambda: fixed_now)
    from pydantic_ai import RunContext
    from pydantic_ai.usage import RunUsage

    ctx = RunContext(deps=None, model=None, usage=RunUsage())
    tool = Time(ctx=ctx, toolset=Utils())
    result = asyncio.run(tool.run())

    local_now = fixed_now.astimezone()
    expected_datetime = local_now.strftime("%A, %B %d, %Y %H:%M %Z")
    assert expected_datetime in result
    assert Utils.get_tool('Time') is Time
    assert all(cls.__name__ != 'Time' for cls in Harness.Instructions)


def harness(cwd=None):
    session = SimpleNamespace(
        cwd=cwd or Path.cwd(),
        session_id="test-session",
    )
    runtime = HarnessAcp(
        session=session,
        usage_reporters=UsageReporterRegistry(),
    )
    with patch.object(sys, "argv", [sys.argv[0]]):
        runtime.settings
    return runtime


def test_harness_ignores_non_progress_tools_in_stuck_loop_detection():
    assert harness().stuck_loop_detection.ignore_tools == {"Files-Edit", "Utils-Sleep"}


def test_harness_tools_have_semantic_kinds():
    classifier = harness().adapter_config.tool_classifier
    expected_kinds = {
        "Files-Read": "read",
        "Files-ReadLine": "read",
        "Files-Write": "move",
        "Files-Edit": "move",
        "Files-Move": "move",
        "Files-Search": "search",
        "Files-Mkdir": "move",
        "Files-Remove": "delete",
        "Terminals-Status": "read",
        "Terminals-Kill": "other",
        "Shell-Run": "other",
        "Python-Run": "other",
        "Python-RunCode": "other",
        "Python-Test": "other",
        "Skills-Load": "read",
        "Todo-Read": "think",
        "Todo-Write": "think",
        "Todo-UpdateStatus": "think",
        "Utils-Sleep": "other",
        "Context-Compact": "think",
        "Management-Activate": "switch_mode",
    }

    for tool_name, expected_kind in expected_kinds.items():
        assert classifier.classify(tool_name) == expected_kind


def test_unclassified_tools_default_to_other_instead_of_name_guesses():
    classifier = HarnessProjectionAwareToolClassifier(
        base_classifier=DefaultToolClassifier(),
        projection_maps=[],
    )

    assert classifier.classify("remote_lookup_entry") == Kinds.OTHER.value
    assert classifier.classify("search_unmapped_records") == Kinds.OTHER.value


def test_execute_from_acp_projection_defaults_to_other():
    class SampleProjectionMap(HarnessCodeModeProjectionMap):
        def get_tool(self, name, default=None):
            return default

    projection_map = SampleProjectionMap(
        tool_names=frozenset({"opaque_operation"}),
    )
    classifier = HarnessProjectionAwareToolClassifier(
        base_classifier=DefaultToolClassifier(),
        projection_maps=[projection_map],
    )

    assert classifier.classify("opaque_operation") == Kinds.OTHER.value


def test_optional_toolsets_have_semantic_kinds():
    from xah.toolsets.kb.toolset import Knowledgebase
    from xah.toolsets.subagent.parent import Parent
    from xah.toolsets.subagent.toolset import Subagent
    from xah.toolsets.web.toolset import Web

    toolsets = [Knowledgebase, Parent, Subagent, Web]
    classifier = HarnessProjectionAwareToolClassifier(
        base_classifier=DefaultToolClassifier(),
        projection_maps=toolsets,
    )
    expected_kinds = {
        "Knowledgebase-Query": "search",
        "Knowledgebase-Get": "read",
        "Knowledgebase-List": "read",
        "Parent-Ask": "other",
        "Subagent-Task": "other",
        "Web-Fetch": "fetch",
        "Web-Research": "search",
        "Web-Request": "fetch",
    }

    for tool_name, expected_kind in expected_kinds.items():
        assert classifier.classify(tool_name) == expected_kind


def test_similarity_validator_has_shared_thresholds():
    from xah.toolsets.fs.similarity import SimilarityValidator

    assert SimilarityValidator.SIMILARITY_MIN_LENGTH == 250
    assert SimilarityValidator.SIMILARITY_MIN_PERCENT == 80


def test_toolset_name_suffix_and_lookup():
    class PreviewTool(Tool):
        args: list[str]

    class PreviewToolset(ToolsetBase):
        @classes
        def Tools(cls):
            return [PreviewTool]

    tool_name = PreviewToolset.get_name(PreviewTool)

    assert PreviewTool.suffix == "PreviewTool"
    assert tool_name == "PreviewToolset-PreviewTool"
    assert PreviewToolset.get_suffix("PreviewTool") == "PreviewTool"
    assert PreviewToolset.get_suffix(tool_name) == "PreviewTool"
    assert PreviewToolset.get_suffix("Foreign-PreviewTool") == "Foreign-PreviewTool"
    assert PreviewToolset.get_tool("PreviewTool") is PreviewTool
    assert PreviewToolset.get_tool(tool_name) is PreviewTool
    default_value = []
    assert PreviewToolset.get_tool("Missing", default=default_value) is default_value
    assert PreviewToolset.get_tool("Foreign-PreviewTool", default=None) is None
    with pytest.raises(KeyError):
        PreviewToolset.get_tool("Missing")
    with pytest.raises(KeyError):
        PreviewToolset.get_tool("Foreign-PreviewTool")


def test_invalid_input_returns_fallback_projection():
    class InvalidInput(Input):
        value: int

    class InvalidTool(Tool, InvalidInput):
        pass

    class InvalidToolset(ToolsetBase):
        @classes
        def Tools(cls):
            return [InvalidTool]

    tool_name = InvalidToolset.get_name(InvalidTool)
    projection = InvalidToolset.project_start(
        tool_name,
        raw_input={"value": "invalid"},
    )

    assert projection.title == f"{tool_name} [INVALID CALL]"
    projected_input = projection.content[0].content.text
    assert "value" in projected_input
    assert "invalid" in projected_input
def test_projected_locations_follow_configured_artifacts_dir(tmp_path):
    cwd = Path(tmp_path)
    runtime = harness(cwd)
    runtime.settings = runtime.settings.model_copy(update={"path": PathAgent(home=cwd / ".custom")})
    projections = compose_projection_maps(runtime.adapter_config.projection_maps)
    args = {"path": ".custom/artifacts/result.json"}
    start = projections.project_start("Files-Metadata", cwd=cwd, raw_input=args)
    assert not start.locations
    progress = projections.project_progress(
        "Files-Metadata", cwd=cwd, raw_input=args, raw_output="sample",
        serialized_output="sample", status="completed",
    )
    assert not progress.locations
    assert progress.content[0].content.text == "sample"


def test_harness_maps_are_available_without_deps_and_use_minimal_projections():
    harness_instance = harness()

    maps = harness_instance.maps

    assert maps
    assert Files in maps
    assert "deps" not in harness_instance.__dict__
    assert harness_instance.adapter_config.projection_maps[0].maps == tuple(maps)
    assert harness_instance.adapter_config.tool_classifier.classify("Files-Write") == "move"

    projection_map = compose_projection_maps(maps)
    write_projection = projection_map.project_start(
        "Files-Write",
        raw_input={"path": "bad.py", "text": "bad"},
    )
    shell_projection = projection_map.project_start(
        Shell.get_name(Run),
        raw_input={"script": "echo hello"},
    )

    write_content = write_projection.content[0]
    assert Path(write_content.path).name == "bad.py"
    assert write_content.new_text == "bad"
    assert "echo hello" in shell_projection.content[0].content.text


def test_shell_validation_uses_agent_output():
    deps = harness().deps
    toolset = deps.toolsets.all.cls[Shell]
    model = TestModel(
        call_tools=[],
        custom_output_args={
            "block": True,
            "reasons": ["SHELL-BLOCK-REASON-4F"],
        }
    )
    deps.model = model
    ctx = RunContext(deps=deps, model=model, usage=RunUsage())
    tool_def = next(iter(toolset.tools.values())).tool_def

    toolset.options.cls[options.Policy].current_value = options.Policies.APPROVAL

    result = asyncio.run(toolset.validate(ctx, tool_def, {"script": "echo hello"}))

    assert result.approval
    assert result.messages.decline == ["SHELL-BLOCK-REASON-4F"]
    assert result.messages.approval == ["SHELL-BLOCK-REASON-4F", "echo hello"]


def test_terminal_run_appends_to_terminal_collection(tmp_path, monkeypatch):
    output_path = Path(tmp_path / "terminal.log")
    monkeypatch.setattr(
        Run,
        "output_path",
        property(lambda self: output_path),
    )
    deps = harness(Path(tmp_path)).deps
    toolset = deps.toolsets.all.cls[Terminals]
    terminals = toolset.terminals
    ctx = RunContext(
        deps=deps,
        model=TestModel(),
        usage=RunUsage(),
        tool_call_id="test-terminal",
    )
    tool = Run(ctx=ctx, toolset=toolset, script="printf hello")
    tool_ref = weakref.ref(tool)

    result = asyncio.run(tool.run())

    assert result.displayed_output == "hello"
    assert tool.terminals is terminals
    assert terminals[0].output_path.read_text() == "hello"
    assert terminals[0].output_size == 5
    assert not hasattr(terminals[0], "tool")

    del tool
    gc.collect()
    assert tool_ref() is None

    management_tool = Status(ctx=ctx, toolset=toolset, terminal_id=terminals[0].id)

    assert management_tool.terminals is terminals
    assert management_tool.terminal is terminals[0]


def test_policy_value_controls_toolset_visibility():
    deps = harness().deps
    shell = deps.toolsets.all.cls[Shell]

    assert shell in deps.toolsets.permitted

    shell.options.cls[options.Policy].current_value = options.Policies.FULL

    assert shell in deps.toolsets.permitted
    assert shell.wrapper not in deps.toolsets.wrapped


def test_todo_policy_controls_visibility():
    deps = harness().deps
    todo = deps.toolsets.all.cls[Todo]

    todo.options.cls[options.Policy].current_value = options.Policies.DISABLED
    assert todo not in deps.toolsets.permitted

    todo.options.cls[options.Policy].current_value = options.Policies.FULL
    assert todo in deps.toolsets.permitted


def test_select_enabled_can_be_overridden():
    class AlwaysEnabled(options.Select):
        @property
        def enabled(self):
            return True

    policy = options.Policy.from_value("Example", options.Policies.DISABLED)
    custom = AlwaysEnabled.from_values(
        values=[options.Policies.DISABLED],
        value=options.Policies.DISABLED,
        description=None,
    )

    assert not policy.enabled
    assert custom.enabled


def test_session_options_include_paths(tmp_path):
    deps = harness(Path(tmp_path)).deps

    assert deps.options.name["PathCwd"].value == Path(tmp_path).resolve()
    assert deps.options.name["PathRead"].value == Path(tmp_path).resolve()
    assert deps.options.name["PathWrite"].value == Path(tmp_path).resolve()
    assert paths.dev_repo.as_posix() in {
        option.value for option in deps.options.name["PathRead"].options
    }


def test_subagent_clone_has_independent_options(tmp_path):
    deps = harness(Path(tmp_path)).deps
    clone = deps.clone_for_subagent()

    deps.toolsets.all.cls[Python].options.cls[options.Policy].current_value = options.Policies.FULL
    clone.toolsets.all.cls[Python].options.cls[options.Policy].current_value = options.Policies.DISABLED
    clone.options.name["PathWrite"].current_value = "/"

    assert deps.toolsets.all.cls[Python].options.cls[options.Policy].value == options.Policies.FULL
    assert clone.toolsets.all.cls[Python].options.cls[options.Policy].value == options.Policies.DISABLED
    assert deps.options.name["PathWrite"].current_value == "."
    assert clone.options.name["PathWrite"].current_value == "/"


def test_deps_update_config_sends_current_visible_options():
    class Client:
        def __init__(self):
            self.updates = []

        async def session_update(self, **kwargs):
            self.updates.append(kwargs)

    root = harness()
    client = Client()
    adapter = root.acp_agent
    adapter.on_connect(client)

    async def exercise():
        await adapter.initialize(protocol_version=1)
        session = await adapter.new_session(cwd=str(root.cwd_default), mcp_servers=[])
        runtime = root.agent_source.get_runtime(session)
        client.updates.clear()
        await runtime.deps.update_config()
        update, = client.updates
        assert update['session_id'] == session.session_id
        assert update['update'].session_update == 'config_option_update'
        assert update['update'].config_options == session.config_options

    asyncio.run(exercise())


def test_acp_provider_updates_dependency_option_state(tmp_path):
    source = SessionAgentSource(HarnessAcp, SETTINGS, usage_reporters=UsageReporterRegistry())
    session = SimpleNamespace(
        cwd=str(tmp_path),
        session_id="session",
        session_model_id=None,
        config_values={"PathRead": "."},
    )
    deps = asyncio.run(source.get_deps(session, None))
    provider = ConfigOptionsProvider(source)

    provider.set_config_option(session, None, "PathRead", "/")
    provider.set_config_option(session, None, "Python/Policy", options.Policies.DISABLED)
    same_deps = asyncio.run(source.get_deps(session, None))

    assert [option.id for option in provider.get_config_options(session, None)] == [
        option.id for option in deps.options if option.VISIBLE
    ]
    assert "PathCwd" in deps.options.name
    assert "PathCwd" not in {
        option.id for option in provider.get_config_options(session, None)
    }
    assert same_deps is deps
    assert source.session_id[session.session_id].deps is deps
    assert deps.options.name["PathRead"].current_value == "/"
    assert deps.toolsets.all.cls[Python].options.cls[options.Policy].value == options.Policies.DISABLED


def test_harness_creates_fresh_agents():
    first = harness().agent
    second = harness().agent

    assert first is not second


def test_harness_subclass_adds_capabilities_without_global_thinking():
    class CustomCapability(AbstractCapability):
        pass

    capability = CustomCapability()

    class CustomHarness(HarnessAcp):
        @cached_property
        def capabilities(self):
            return [capability]

    selected = CustomHarness(
        session=SimpleNamespace(cwd=Path.cwd(), session_id="test-session"),
        usage_reporters=UsageReporterRegistry(),
    )

    assert selected.capabilities == [capability]
    from pydantic_ai.capabilities import Thinking

    assert capability in selected.agent_capabilities
    assert not any(isinstance(item, Thinking) for item in selected.agent_capabilities)
    assert selected.model_traffic_logger in selected.agent_capabilities
    assert selected.context_manager in selected.agent_capabilities

def test_harness_subclass_defines_its_toolset_catalogue():
    class Planner(HarnessAcp):
        title = "Planner"

        @classes
        def Toolsets(cls):
            return [Todo, Utils]

    session = SimpleNamespace(cwd=Path.cwd(), session_id="test-session")
    planner = Planner(
        session=session,
        usage_reporters=UsageReporterRegistry(),
    )

    assert planner.name == "Planner"
    assert planner.title == "Planner"
    assert planner.Toolsets == [Todo, Utils]
    assert planner.deps.toolsets.all.cls[Todo].name == "Todo"
    assert planner.deps.toolsets.all is planner.deps.toolsets.all


def test_harness_flattens_toolset_option_lists():
    class ExtraOption(options.Select):
        pass

    class MultiOptionToolset(ToolsetBase):
        """Tools with an additional configuration option."""

        @cached_property
        def options(self):
            return ilist([
                options.Policy.from_value(self.name),
                ExtraOption.from_values(
                    name=self.name,
                    values=["one", "two"],
                    value="one",
                    description="Additional setting.",
                ),
            ])

    class MultiOptionHarness(HarnessAcp):
        @classes
        def Toolsets(cls):
            return [Utils, MultiOptionToolset]

    selected = MultiOptionHarness(
        session=SimpleNamespace(cwd=Path.cwd(), session_id="test-session"),
        usage_reporters=UsageReporterRegistry(),
    )

    assert [
        option.id
        for option in selected.deps.options
        if option.id.startswith(("MultiOptionToolset/", "Utils/"))
    ] == [
        "MultiOptionToolset/ExtraOption",
        "MultiOptionToolset/Policy",
        "Utils/Policy",
    ]
    assert selected.deps.toolsets.all[0] in selected.deps.toolsets.permitted

    selected.deps.toolsets.all[0].options.cls[options.Policy].current_value = options.Policies.DISABLED

    assert selected.deps.toolsets.all[0] not in selected.deps.toolsets.permitted
