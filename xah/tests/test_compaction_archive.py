import asyncio
import hashlib
import shutil
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic_acp import AcpSessionContext, FileSessionStore
from pydantic_acp.runtime.prompts import dump_message_history, load_message_history
from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    SystemPromptPart,
    TextPart,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)

from xah.caps.context import AgentSummaryContextManager
from xah.toolsets.context.compact import Compaction


@pytest.fixture
def model_history():
    tool_name = "inspect_sample"
    tool_call_id = "call-91d2"
    return [
        ModelRequest(
            parts=[
                SystemPromptPart(content="Follow the synthetic review workflow."),
                UserPromptPart(content="Review the sample and note all constraints."),
            ],
        ),
        ModelResponse(
            parts=[
                ThinkingPart(content="Check the sample before concluding."),
                ToolCallPart(
                    tool_name=tool_name,
                    args={"path": "fixtures/sample.txt"},
                    tool_call_id=tool_call_id,
                ),
            ],
        ),
        ModelRequest(
            parts=[
                ToolReturnPart(
                    tool_name=tool_name,
                    content="Two synthetic records were found.",
                    tool_call_id=tool_call_id,
                ),
            ],
        ),
        ModelResponse(parts=[TextPart(content="The sample has two records.")]),
    ]


def test_compaction_archives_full_history_and_adds_session_path(
    tmp_path,
    monkeypatch,
    model_history,
):
    session_id = "session-4b81"
    context_manager = AgentSummaryContextManager(
        max_tokens=1000,
        token_counter=lambda messages: len(messages) * 100,
    )
    summary = "Synthetic continuation summary."
    archive = tmp_path / '.agent-profile' / 'compaction' / f'{session_id}-sample.json'
    context_manager.request_compaction(Compaction(f'{summary} {archive}', archive))
    expected_history = [
        *model_history,
        ModelRequest(parts=[UserPromptPart("Continue review.")]),
    ]
    request_context = SimpleNamespace(messages=list(expected_history))
    system_parts = [SystemPromptPart(content="Preserve the synthetic system instruction.")]

    async def plan_compression(messages, *, force):
        return SimpleNamespace(
            cutoff_index=2,
            system_parts=system_parts,
            preserved_messages=[messages[-1]],
        )

    monkeypatch.setattr(
        context_manager._summarization_processor,
        "plan_compression",
        plan_compression,
    )
    ctx = SimpleNamespace(
        conversation_id=session_id,
        deps=SimpleNamespace(
            cwd_default=tmp_path,
            settings=SimpleNamespace(path=SimpleNamespace(home=tmp_path / ".agent-profile")),
            models=SimpleNamespace(
                current=SimpleNamespace(CONTEXT_COMPACTION_THRESHOLD=0.75),
            ),
        ),
        messages=request_context.messages,
    )

    asyncio.run(context_manager.before_model_request(ctx, request_context))

    archive_directory = tmp_path / ".agent-profile" / "compaction"
    archive_path = next(archive_directory.glob("*.json"))
    archived_history = load_message_history(archive_path.read_text(encoding="utf-8"))

    assert archive_path.name.startswith(f"{session_id}-")
    assert dump_message_history(archived_history) == dump_message_history(expected_history)
    assert str(archive_path) in request_context.messages[0].parts[1].content
    assert request_context.messages[-1] == expected_history[-1]


def test_archive_write_error_preserves_live_history(tmp_path, monkeypatch, model_history):
    context_manager = AgentSummaryContextManager(
        max_tokens=1000,
        token_counter=lambda messages: len(messages) * 100,
    )
    archive = tmp_path / '.agent-profile' / 'compaction' / 'sample.json'
    context_manager.request_compaction(Compaction('Synthetic continuation summary.', archive))
    original_messages = [*model_history, ModelRequest(parts=[UserPromptPart("Continue review.")])]
    live_messages = list(original_messages)
    request_context = SimpleNamespace(messages=live_messages)
    system_parts = [SystemPromptPart(content="Preserve the synthetic system instruction.")]

    async def plan_compression(messages, *, force):
        return SimpleNamespace(
            cutoff_index=2,
            system_parts=system_parts,
            preserved_messages=[messages[-1]],
        )

    monkeypatch.setattr(
        context_manager._summarization_processor,
        "plan_compression",
        plan_compression,
    )

    def fail_write_text(self, data, *args, **kwargs):
        raise OSError("synthetic archive write failure")

    monkeypatch.setattr(Path, "write_text", fail_write_text)
    ctx = SimpleNamespace(
        conversation_id="session-4b81",
        deps=SimpleNamespace(
            cwd_default=tmp_path,
            settings=SimpleNamespace(path=SimpleNamespace(home=tmp_path / ".agent-profile")),
            models=SimpleNamespace(
                current=SimpleNamespace(CONTEXT_COMPACTION_THRESHOLD=0.75),
            ),
        ),
        messages=request_context.messages,
    )

    with pytest.raises(OSError, match="synthetic archive write failure"):
        asyncio.run(context_manager.before_model_request(ctx, request_context))

    assert request_context.messages is live_messages
    assert ctx.messages is live_messages
    assert not list((tmp_path / ".agent-profile" / "compaction").glob("*.json"))


def test_compaction_archives_history_from_real_session_copy(tmp_path, monkeypatch, model_history):
    session_id = "sample-session-31"
    session_root = tmp_path / "session-store"
    session_store = FileSessionStore(session_root)
    now = datetime.now(UTC)
    session_store.save(
        AcpSessionContext(
            session_id=session_id,
            cwd=tmp_path,
            created_at=now,
            updated_at=now,
            message_history_json=dump_message_history(model_history),
        ),
    )

    source_file = session_root / f"{session_id}.json"
    original_bytes = source_file.read_bytes()
    backup_root = tmp_path / "session-copy"
    backup_root.mkdir()
    backup_file = backup_root / source_file.name
    shutil.copy2(source_file, backup_file)
    session = FileSessionStore(backup_root).get(session_id)

    assert session is not None
    assert session.message_history_json
    messages = load_message_history(session.message_history_json)

    context_manager = AgentSummaryContextManager(
        max_tokens=1_000_000,
        token_counter=lambda history: len(history) * 100,
    )
    archive = tmp_path / '.agent-profile' / 'compaction' / f'{session_id}-sample.json'
    context_manager.request_compaction(Compaction('Synthetic integration continuation.', archive))
    expected_digest = hashlib.sha256(dump_message_history(messages).encode("utf-8")).digest()
    request_context = SimpleNamespace(messages=messages)

    async def plan_compression(history, *, force):
        return SimpleNamespace(
            cutoff_index=1,
            system_parts=[],
            preserved_messages=history[1:],
        )

    monkeypatch.setattr(
        context_manager._summarization_processor,
        "plan_compression",
        plan_compression,
    )
    ctx = SimpleNamespace(
        conversation_id=session.session_id,
        deps=SimpleNamespace(
            cwd_default=tmp_path,
            settings=SimpleNamespace(path=SimpleNamespace(home=tmp_path / ".agent-profile")),
            models=SimpleNamespace(
                current=SimpleNamespace(CONTEXT_COMPACTION_THRESHOLD=0.75),
            ),
        ),
        messages=messages,
    )

    asyncio.run(context_manager.before_model_request(ctx, request_context))

    archive_directory = tmp_path / ".agent-profile" / "compaction"
    archive_path = next(archive_directory.glob("*.json"))
    archive_digest = hashlib.sha256(archive_path.read_bytes()).digest()

    assert archive_path.name.startswith(f"{session.session_id}-")
    assert archive_digest == expected_digest
    assert source_file.read_bytes() == original_bytes
    assert backup_file.read_bytes() == original_bytes
