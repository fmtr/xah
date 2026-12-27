from types import SimpleNamespace

import pytest
from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.usage import RunUsage

from corio import Path, strings
from corio.iterator import ilist
from xah.toolsets.skills.list import List
from xah.toolsets.skills.load import Load
from xah.toolsets.skills.toolset import Skills


@pytest.fixture
def skills_environment(tmp_path):
    skills_path = Path(tmp_path / "skills")
    style_path = skills_path / "python" / "style"
    style_path.mkdir(parents=True)
    (style_path / "SKILL.md").write_text(
        strings.trim("""
            ---
            name: style
            description: Style summary.
            ---
            STYLE-BODY-MARKER-61A4
        """)
    )

    tests_path = skills_path / "python" / "tests"
    tests_path.mkdir(parents=True)
    (tests_path / "SKILL.md").write_text(
        strings.trim("""
            ---
            name: tests
            description: Test summary.
            ---
            TEST-BODY-MARKER-92BC
        """)
    )

    settings = SimpleNamespace(
        path=SimpleNamespace(
            skills=skills_path,
            agents_dir=".agents",
            skills_dir="skills",
        )
    )
    toolset = Skills(settings, Path(tmp_path))
    ctx = RunContext(
        deps=SimpleNamespace(toolsets=ilist([toolset]), approval_bridge=None),
        model=None,
        usage=RunUsage(),
        pending_messages=[],
    )
    return SimpleNamespace(toolset=toolset, ctx=ctx)


@pytest.mark.asyncio
async def test_skill_load_preserves_model_request_prefix(skills_environment):
    requests = []

    def respond(messages, info):
        requests.append((info.instructions, info.function_tools, list(messages)))
        if len(requests) == 1:
            call = ToolCallPart(Skills.get_name(Load), {'skill_ids': ['python/style']})
            return ModelResponse(parts=[call])
        return ModelResponse(parts=[TextPart('Done')])

    deps = skills_environment.ctx.deps
    deps.settings = SimpleNamespace(is_stacktrace_private_default=True)
    agent = Agent(FunctionModel(respond), toolsets=[skills_environment.toolset])
    await agent.run('Review sample.', deps=deps)
    before, after = requests
    assert not before[0]
    assert before[:2] == after[:2]
    assert before[2] == after[2][:len(before[2])]
    assert 'STYLE-BODY-MARKER-61A4' in after[2][-1].parts[0].content.output


@pytest.mark.asyncio
async def test_skills_list_and_load_outputs(skills_environment):
    toolset = skills_environment.toolset
    ctx = skills_environment.ctx

    assert Skills.get_tool("List", None) is None
    assert Skills.get_tool("list") is List
    assert Skills.get_tool("load") is Load

    assert not await toolset.get_instructions(ctx)

    listed = await List(ctx=ctx, toolset=toolset).run()
    assert "python/style" in listed.output
    assert "Style summary." in listed.output
    assert "STYLE-BODY-MARKER-61A4" not in listed.output

    output = await Load(
        ctx=ctx,
        toolset=toolset,
        skill_ids=["python/style"],
    ).run()
    assert 'STYLE-BODY-MARKER-61A4' in output.output
    assert 'TEST-BODY-MARKER-92BC' not in output.output
    assert toolset.loaded_ids == {'python/style'}
    assert not await toolset.get_instructions(ctx)

    listed = await List(ctx=ctx, toolset=toolset).run()
    assert "Test summary." in listed.output
    assert "TEST-BODY-MARKER-92BC" not in listed.output

    tool_def = toolset.tools[Skills.get_name(Load)].tool_def
    with pytest.raises(ModelRetry) as error:
        await toolset.validate(ctx, tool_def, {"skill_ids": ["python/style"]})
    assert "python/style" in str(error.value)


@pytest.mark.asyncio
async def test_loaded_skill_duplicates_are_validation_errors(skills_environment):
    toolset = skills_environment.toolset
    ctx = skills_environment.ctx

    await Load(ctx=ctx, toolset=toolset, skill_ids=["python/style"]).run()
    tool_def = toolset.tools[Skills.get_name(Load)].tool_def
    with pytest.raises(ModelRetry) as error:
        await toolset.validate(
            ctx,
            tool_def,
            {"skill_ids": ["python/style", "python/tests"]},
        )

    assert "python/style" in str(error.value)

    assert toolset.loaded_ids == {'python/style'}

    await Load(ctx=ctx, toolset=toolset, skill_ids=['python/tests']).run()
    assert toolset.loaded_ids == {'python/style', 'python/tests'}

    listed = await List(ctx=ctx, toolset=toolset).run()
    assert 'Test summary.' in listed.output
    assert 'Style summary.' in listed.output


@pytest.mark.asyncio
async def test_invalid_skill_ids_are_validation_errors(skills_environment):
    toolset = skills_environment.toolset
    ctx = skills_environment.ctx
    tool_def = toolset.tools[Skills.get_name(Load)].tool_def

    with pytest.raises(ModelRetry) as error:
        await toolset.validate(ctx, tool_def, {"skill_ids": ["missing/skill"]})

    assert "missing/skill" in str(error.value)


@pytest.mark.asyncio
async def test_skills_can_be_reloaded_after_compaction(skills_environment):
    toolset = skills_environment.toolset
    ctx = skills_environment.ctx
    await Load(ctx=ctx, toolset=toolset, skill_ids=['python/style']).run()

    toolset.after_compress()

    assert not toolset.loaded_ids
    tool_def = toolset.tools[Skills.get_name(Load)].tool_def
    await toolset.validate(ctx, tool_def, {'skill_ids': ['python/style']})


@pytest.mark.filterwarnings(
    "ignore::UserWarning:pydantic_deep.features.skills.directory"
)
def test_skill_discovery_requires_frontmatter(tmp_path):
    skill_path = Path(tmp_path / ".agents" / "skills" / "example")
    skill_path.mkdir(parents=True)
    settings = SimpleNamespace(
        path=SimpleNamespace(
            skills=Path(tmp_path / "global-skills"),
            agents_dir=".agents",
            skills_dir="skills",
        )
    )

    (skill_path / "SKILL.md").write_text(
        strings.trim("""
            # Example
            Use this guidance.
        """)
    )
    without_frontmatter = Skills(settings, Path(tmp_path))
    assert [skill.id for skill in without_frontmatter.skills] == []

    (skill_path / "SKILL.md").write_text(
        strings.trim("""
            ---
            name: example
            description: Example guidance.
            ---
            Use this guidance.
        """)
    )
    with_frontmatter = Skills(settings, Path(tmp_path))
    assert [skill.id for skill in with_frontmatter.skills] == ["example"]
