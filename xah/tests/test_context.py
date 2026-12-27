import asyncio
import math
from types import SimpleNamespace

import pytest
from corio import Path
from xah.harness.deps import HarnessDeps

from pydantic_ai import Agent, RunContext
from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    SystemPromptPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.usage import RequestUsage, RunUsage
from pydantic_ai_summarization import count_tokens_approximately

from xah.caps.context import AgentSummaryContextManager
from xah.server.acp.usage import UsageReporter, UsageReporterRegistry
from xah.toolsets.context.compact import Compact, Compaction
from xah.toolsets.skills.load import Load
from xah.toolsets.skills.toolset import Skills
from xah.toolsets.todo.read import Read
from xah.toolsets.todo.item import TodoItem
from xah.toolsets.todo.toolset import Todo
from xah.toolsets.context.toolset import Context


def test_measured_usage_and_pending_tool_result_trigger_compaction_warning():
    reporter = UsageReporter()
    manager = AgentSummaryContextManager(max_tokens=1000, on_usage_update=reporter.report)
    models = SimpleNamespace(current=SimpleNamespace(CONTEXT_COMPACTION_THRESHOLD=0.8))
    ctx = RunContext(deps=SimpleNamespace(models=models), model=None, usage=RunUsage())
    asyncio.run(manager.for_run(ctx))
    response = ModelResponse(
        parts=[ToolCallPart('sample', {}, tool_call_id='a')],
        usage=RequestUsage(input_tokens=700, cache_read_tokens=600, output_tokens=90),
    )
    messages = [
        ModelRequest(parts=[UserPromptPart('start')]),
        ModelResponse(parts=[TextPart('ok')], usage=RequestUsage(input_tokens=500)),
        ModelRequest(parts=[UserPromptPart('continue')]),
        response,
        ModelRequest(parts=[ToolReturnPart('sample', 'x' * 40, tool_call_id='a')]),
    ]
    request = SimpleNamespace(messages=messages)
    asyncio.run(manager.after_model_request(ctx, request_context=request, response=response))
    assert reporter.used == 790
    asyncio.run(manager.before_model_request(ctx, request))
    assert reporter.used == 800
    assert isinstance(request.messages[-1].parts[-1], SystemPromptPart)
    assert len(messages[-1].parts) == 1


def test_unmeasured_messages_use_estimate_until_provider_reports_input():
    manager = AgentSummaryContextManager(token_counter=lambda messages: len(messages) * 10)
    messages = [
        ModelRequest(parts=[UserPromptPart('start')]),
        ModelResponse(parts=[TextPart('ok')], usage=RequestUsage(output_tokens=3)),
        ModelRequest(parts=[UserPromptPart('continue')]),
    ]
    assert asyncio.run(manager.context_tokens(messages)) == 30


def test_compact_requests_context_manager_compaction(tmp_path):
    context_manager = AgentSummaryContextManager()
    path = SimpleNamespace(home=tmp_path / '.agent', skills=tmp_path, agents_dir='.agents', skills_dir='skills')
    settings = SimpleNamespace(path=path)
    skills = Skills(settings, tmp_path)
    skills.loaded_ids.update(['sample/a', 'sample/b'])
    todo = Todo()
    todo.list.items.append(TodoItem(content='task-marker'))
    ctx = RunContext(
        deps=SimpleNamespace(context_manager=context_manager, cwd_default=tmp_path,
                             settings=settings, toolsets=SimpleNamespace(permitted=[todo, skills])),
        tool_call_metadata={'cell_id': 'task-cell'},
        model=None,
        usage=RunUsage(),
    )
    toolset = Context()
    summary = "Synthetic summary payload for the test."

    result = asyncio.run(Compact(ctx=ctx, toolset=toolset, summary=summary).run())

    pending = context_manager._pending
    assert pending.summary == result.output
    assert summary in result.output
    assert str(pending.archive_path) in result.output
    assert todo.get_name(Read) in result.output and 'task-marker' not in result.output
    assert skills.get_name(Load) in result.output
    assert 'sample/a' in result.output and 'sample/b' in result.output
    assert skills.loaded_ids == {'sample/a', 'sample/b'}


def test_compaction_keeps_history_ending_with_model_request(monkeypatch, tmp_path):
    context_manager = AgentSummaryContextManager(
        max_tokens=1000,
        compress_threshold=0.5,
        token_counter=lambda messages: len(messages),
    )
    tool_name = Context.get_name(Compact)
    summary = "Synthetic continuation summary."
    compact_call = ToolCallPart(
        tool_name=tool_name,
        args={"summary": summary},
        tool_call_id="compact-call",
    )
    # Removing the compact tool call and its result leaves this response at the tail.
    history = [
        ModelRequest(parts=[UserPromptPart("Continue the synthetic task.")]),
        ModelResponse(parts=[TextPart("Compacting now."), compact_call]),
        ModelRequest(
            parts=[
                ToolReturnPart(
                    tool_name=tool_name,
                    content="Compaction requested.",
                    tool_call_id="compact-call",
                ),
            ],
        ),
    ]

    async def plan_compression(messages, *, force):
        return SimpleNamespace(
            cutoff_index=1,
            system_parts=[],
            preserved_messages=messages[1:],
        )

    monkeypatch.setattr(
        context_manager._summarization_processor,
        "plan_compression",
        plan_compression,
    )
    request_context = SimpleNamespace(messages=history)
    deps = SimpleNamespace(
        cwd_default=tmp_path,
        settings=SimpleNamespace(
            path=SimpleNamespace(home=tmp_path / ".agent-profile"),
            is_stacktrace_private_default=True,
        ),
        models=SimpleNamespace(current=SimpleNamespace(CONTEXT_COMPACTION_THRESHOLD=0.75)),
    )
    ctx = RunContext(
        deps=deps,
        model=None,
        usage=RunUsage(),
        conversation_id="session-synthetic-1",
    )
    context_manager.request_compaction(Compaction(summary, tmp_path / 'history.json'))

    asyncio.run(context_manager.before_model_request(ctx, request_context))

    assert isinstance(request_context.messages[-1], ModelRequest)


def test_compaction_removes_its_context_tool_exchange(tmp_path):
    context_manager = AgentSummaryContextManager(max_tokens=1000, compress_threshold=0.5)
    deps = SimpleNamespace(
        context_manager=context_manager,
        toolsets=SimpleNamespace(permitted=[]),
        cwd_default=tmp_path,
        settings=SimpleNamespace(
            path=SimpleNamespace(home=tmp_path / ".agent-profile"),
            is_stacktrace_private_default=True,
        ),
        models=SimpleNamespace(current=SimpleNamespace(CONTEXT_COMPACTION_THRESHOLD=0.75)),
    )
    ctx = RunContext(
        deps=deps,
        model=None,
        usage=RunUsage(),
        conversation_id="session-synthetic-2",
        tool_call_metadata={'cell_id': 'compact-call'},
    )
    toolset = Context()
    summary = "Synthetic continuation summary for the next step."
    tool_name = Context.get_name(Compact)
    tool_call_id = "compact-call"
    tool_response = ModelResponse(
        parts=[
            ToolCallPart(
                tool_name=tool_name,
                args={"summary": summary},
                tool_call_id=tool_call_id,
            ),
        ],
    )

    tool_result = asyncio.run(Compact(ctx=ctx, toolset=toolset, summary=summary).run())
    request_context = SimpleNamespace(
        messages=[
            ModelRequest(parts=[UserPromptPart("Continue the synthetic task.")]),
            tool_response,
            ModelRequest(
                parts=[
                    ToolReturnPart(
                        tool_name=tool_name,
                        content=tool_result.output,
                        tool_call_id=tool_call_id,
                    ),
                ],
            ),
        ],
    )

    asyncio.run(context_manager.before_model_request(ctx, request_context))

    messages = request_context.messages
    compact_tool_calls = [
        part
        for message in messages
        for part in message.parts
        if isinstance(part, ToolCallPart) and part.tool_name == tool_name
    ]
    compact_tool_returns = [
        part
        for message in messages
        for part in message.parts
        if isinstance(part, ToolReturnPart) and part.tool_name == tool_name
    ]
    assert context_manager.compression_count == 1
    summary_parts = [
        part
        for message in messages
        for part in message.parts
        if isinstance(part, UserPromptPart) and summary in part.content
    ]
    assert len(summary_parts) == 1
    assert not compact_tool_calls and not compact_tool_returns, (
        compact_tool_calls,
        compact_tool_returns,
    )


@pytest.mark.asyncio
async def test_compaction_history_is_replaced_before_the_next_tool_round(tmp_path):
    history = []
    for turn in range(12):
        task = f"Synthetic task update {turn}: inspect a module, preserve behavior, and continue. "
        evidence = f"Synthetic local fixture evidence {turn}; no production data. " * 60
        history.append(ModelRequest(parts=[UserPromptPart(task + evidence)]))
        result = f"Completed synthetic step {turn}; findings and next action recorded. "
        detail = f"Synthetic result {turn}: checked the call path and regression condition. " * 60
        history.append(ModelResponse(parts=[TextPart(result + detail)]))
    history.append(ModelRequest(parts=[UserPromptPart("Continue synthetic verification.")]))

    maximum = math.floor(count_tokens_approximately(history) / 0.78)
    context_manager = AgentSummaryContextManager(max_tokens=maximum, compress_threshold=0.5)
    deps = HarnessDeps(
        context_manager=context_manager,
        models=SimpleNamespace(current=SimpleNamespace(CONTEXT_COMPACTION_THRESHOLD=0.75)),
        toolsets_classes=[Context],
        cwd_default=Path(tmp_path),
        settings=SimpleNamespace(
            path=SimpleNamespace(home=tmp_path / ".agent-profile"),
            is_stacktrace_private_default=True,
        ),
    )
    summary = "Synthetic continuation summary preserving completed work and next verification. " * 60
    compact_tool_name = Context.get_name(Compact)
    follow_up = []
    requests = []

    def respond(messages, _agent_info):
        warning_received = sum(
            compact_tool_name in part.content
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, (SystemPromptPart, UserPromptPart))
        )
        requests.append(
            (
                len(messages),
                warning_received,
                count_tokens_approximately(messages),
            ),
        )
        if warning_received and context_manager.compression_count < 2:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name='execute',
                        args={'code': f'saved = 42\ntool.context.compact(summary={summary!r})'},
                        tool_call_id=f"compact-{len(requests)}",
                    ),
                ],
            )
        if context_manager.compression_count == 1 and not follow_up:
            follow_up.append(messages)
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name='execute',
                        args={'code': 'saved'},
                        tool_call_id="advance-synthetic-step",
                    ),
                ],
            )
        return ModelResponse(parts=[TextPart("Synthetic verification complete.")])

    agent = Agent(
        FunctionModel(respond),
        deps_type=HarnessDeps,
        capabilities=[context_manager],
        toolsets=[deps.toolsets.repl],
    )

    try:
        result = await agent.run('Continue synthetic verification.', deps=deps, message_history=history)
    finally:
        await deps.toolsets.repl.close_session()
    returns = [part for msg in result.all_messages() for part in msg.parts if isinstance(part, ToolReturnPart)]
    assert [part.content for part in returns] == ['42']

    assert requests[0][2] / maximum >= 0.75
    assert requests[1][2] / maximum < 0.75, requests
    assert context_manager.compression_count == 1, requests
    assert len(requests) == 3, requests
    assert [request[1] for request in requests] == [1, 0, 0]
    assert sum(
        part.content.count(summary.strip())
        for message in follow_up[0] if isinstance(message, ModelRequest)
        for part in message.parts if isinstance(part, UserPromptPart)
    ) == 1
    assert requests[1][0] < requests[0][0]


def test_context_compaction_warning_interpolates_usage_and_tool_names():
    toolset_name = "CONTEXT-TOOLSET-71"
    tool_name = "COMPACT-TOOL-82"
    warning = Context.COMPACTION_REQUIRED_MESSAGE.format(
        usage=0.8,
        toolset_name=toolset_name,
        tool_name=tool_name,
    )

    assert "80%" in warning
    assert toolset_name in warning
    assert tool_name in warning
    assert Compact.model_fields["summary"].description


def test_agent_summary_context_manager_replaces_history_without_summarizer(monkeypatch, tmp_path):
    changes = []
    context_manager = AgentSummaryContextManager(
        max_tokens=1000,
        token_counter=lambda messages: len(messages) * 100,
        on_before_compress=lambda messages, cutoff: changes.append(("before", cutoff)),
        on_after_compress=lambda messages, summarized, summary: changes.append(
            ("after", summarized, summary)
        ),
    )
    system = SystemPromptPart(content="Keep the harness instructions.")
    messages = [
        ModelRequest(parts=[system, UserPromptPart(content="Synthetic task alpha.")]),
        ModelResponse(parts=[TextPart(content="Synthetic step one complete.")]),
        ModelRequest(parts=[UserPromptPart(content="Continue synthetic task.")]),
    ]
    request_context = SimpleNamespace(messages=messages)
    summary = "Synthetic summary: step one complete; step two remains."

    async def unexpected_summary(*args, **kwargs):
        raise AssertionError("The supplied summary should bypass the summarization model.")

    assert context_manager._summarization_processor is not None
    monkeypatch.setattr(
        context_manager._summarization_processor,
        "_create_summary",
        unexpected_summary,
    )
    context_manager.request_compaction(Compaction(summary, tmp_path / 'history.json'))
    deps = SimpleNamespace(
        cwd_default=tmp_path,
        settings=SimpleNamespace(
            path=SimpleNamespace(home=tmp_path / ".agent-profile"),
            is_stacktrace_private_default=True,
        ),
        models=SimpleNamespace(
            current=SimpleNamespace(CONTEXT_COMPACTION_THRESHOLD=0.75),
        ),
    )
    ctx = RunContext(
        deps=deps,
        model=None,
        usage=RunUsage(),
        conversation_id="session-synthetic-3",
    )

    asyncio.run(context_manager.before_model_request(ctx, request_context))

    compacted = request_context.messages
    assert len(compacted) == 2
    assert compacted[0].parts[0] == system
    assert summary in compacted[0].parts[1].content
    assert compacted[1] == messages[2]
    assert changes[0] == ("before", 2)
    assert changes[1][:2] == ("after", True)
    assert summary in changes[1][2]
    assert context_manager.compression_count == 1


def test_usage_reporter_keeps_latest_context_usage():
    reporter = UsageReporter()
    reporter.begin(SimpleNamespace(context_window=1000))

    reporter.report(0.2, 200, 1000)
    reporter.report(0.1, 100, 1000)

    assert reporter.active_model.context_window == 1000
    assert reporter.used == 100
    assert reporter.size == 1000


def test_usage_reporters_are_independent_per_session():
    reporters = UsageReporterRegistry()
    first = reporters.for_session("session-1")
    second = reporters.for_session("session-2")

    first.report(0.2, 200, 1000)

    assert first is not second
    assert second.used is None
    assert second.size is None
