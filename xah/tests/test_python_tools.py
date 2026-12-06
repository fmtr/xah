import asyncio
import re
from types import SimpleNamespace

import pytest
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.usage import RunUsage

from corio import Path
from corio.iterator import ilist
from xah.options.path import PathCwd, PathRead
from xah.toolsets.base.tool import Messages, Validation
from xah.toolsets.python.pip import Pip
from xah.toolsets.python.inspect import Inspect
from xah.toolsets.python.references import References
from xah.toolsets.python.symbols import Symbols
from xah.toolsets.python.run import Run
from xah.toolsets.python.run_code import RunCode
from xah.toolsets.python.test import Test as PythonTest
from xah.toolsets.python.toolset import Python


def context(tmp_path):
    toolset = Python()
    cwd = Path(tmp_path)
    deps = SimpleNamespace(
        toolsets=ilist([toolset]),
        approval_bridge=None,
        options=ilist([
            PathCwd.from_cwd(cwd=cwd, description="Working directory."),
            PathRead.from_cwd(cwd=cwd, description="Readable paths."),
        ]),
    )
    return RunContext(deps=deps, model=None, usage=RunUsage())


def make(tool_class, ctx, **kwargs):
    return tool_class(ctx=ctx, toolset=ctx.deps.toolsets.cls[Python], **kwargs)


def test_public_name_schema_and_dsl_expression(tmp_path):
    ctx = context(tmp_path)
    tool = make(Run, ctx, args=["script.py"])
    schema = Run.model_json_schema()

    assert tool.name == "Python-Run"
    assert Run.description
    assert "ctx" not in schema["properties"]
    assert schema["properties"]["args"]["description"]
    assert tool.expression.tokens(args_only=False) == ["python", "script.py"]


def test_registered_tool_schema_excludes_context(tmp_path):
    ctx = context(tmp_path)
    toolset = ctx.deps.toolsets.cls[Python]
    tool_definition = toolset.tools[toolset.get_name(Run)].tool_def

    assert "ctx" not in tool_definition.parameters_json_schema["properties"]


@pytest.mark.parametrize("tool_class", [Inspect, References, Symbols])
def test_registered_symbol_schema_uses_a_portable_pattern(tool_class, tmp_path):
    toolset = context(tmp_path).deps.toolsets.cls[Python]
    name = toolset.get_name(tool_class)
    schema = toolset.tools[name].tool_def.parameters_json_schema
    pattern = schema["properties"]["symbol"].get("pattern")
    if pattern is None:
        return

    # Pydantic accepts Rust regex syntax that the Responses API can reject.
    # Compile with Python re to catch the reported escape locally, without an API call.
    re.compile(pattern)


@pytest.mark.parametrize("tool_class", [Inspect, References, Symbols])
def test_registered_symbol_tool_validates_arguments_locally(tool_class, tmp_path):
    ctx = context(tmp_path)
    toolset = ctx.deps.toolsets.cls[Python]
    name = toolset.get_name(tool_class)
    definition = toolset.tools[name].tool_def

    symbol = "orchard.Érable.récolter"
    instance = toolset.init_tool(ctx, definition, {"symbol": symbol})
    assert instance.symbol == symbol

    for invalid in ("", "orchard..tree", "orchard.class", "orchard; import tree"):
        with pytest.raises(ModelRetry):
            toolset.init_tool(ctx, definition, {"symbol": invalid})


def test_tool_argument_errors_hide_context_and_external_urls(tmp_path):
    ctx = context(tmp_path)
    toolset = ctx.deps.toolsets.cls[Python]
    tool_definition = toolset.tools[toolset.get_name(Run)].tool_def

    with pytest.raises(ModelRetry) as error:
        toolset.init_tool(ctx, tool_definition, {})

    message = str(error.value)
    assert "ctx" not in message
    assert "deps" not in message
    assert "https://errors.pydantic.dev" not in message
    assert "args" in message


def test_basic_python_tool_expressions(tmp_path):
    ctx = context(tmp_path)

    assert make(Pip, ctx, args=["install", "example"]).expression.tokens(args_only=False) == [
        "python",
        "-m",
        "pip",
        "install",
        "example",
    ]
    assert make(RunCode, ctx, code="print(1)").expression.tokens(args_only=False) == [
        "python",
        "-c",
        "print(1)",
    ]
    assert make(PythonTest, ctx).expression.tokens(args_only=False) == ["python", "-m", "pytest"]


def test_python_tools_run_from_selected_project(tmp_path):
    project = Path(tmp_path / "workspace")
    project.mkdir()
    ctx = context(tmp_path)
    tools = [
        make(Run, ctx, args=["script.py"], project="workspace"),
        make(RunCode, ctx, code="pass", project="workspace"),
        make(Inspect, ctx, symbol="sample_package.module", project="workspace"),
        make(PythonTest, ctx, tests=["tests/test_example.py"], project="workspace"),
    ]

    assert all(tool.project == project for tool in tools)
    assert all(tool.cwd == project for tool in tools)
    schemas = [type(tool).model_json_schema() for tool in tools]
    assert all("project" in schema["properties"] for schema in schemas)
    assert tools[-1].expression.tokens()[-1] == "tests/test_example.py"


def test_python_tool_projects_are_limited_to_readable_paths(tmp_path):
    ctx = context(tmp_path)

    with pytest.raises(ValueError, match="PathRead"):
        make(PythonTest, ctx, project="..")


def test_python_run_rejects_missing_arguments(tmp_path):
    ctx = context(tmp_path)
    tool = make(Run, ctx, args=[])
    tool.validation = Validation()
    asyncio.run(tool.validate())

    assert tool.validation.abort
    assert len(tool.validation.messages.errors) == 1


def test_run_code_has_no_length_limit(tmp_path):
    ctx = context(tmp_path)
    tool = make(RunCode, ctx, code="x" * 1001)
    tool.validation = Validation()
    asyncio.run(tool.validate())
    assert tool.validation.messages == Messages()
