import pytest
from corio import Path
from pydantic import ValidationError
from pydantic_ai import RunContext
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RunUsage

from xah.examples.m02.e09_paths import CopyNote, NoteWorkshop
from xah.harness.deps import HarnessDeps
from xah.options.path import PathRead, PathWrite


@pytest.mark.asyncio
async def test_copy_between_selected_directories(tmp_path):
    incoming = tmp_path / 'alpha'
    outgoing = tmp_path / 'beta'
    incoming.mkdir()
    outgoing.mkdir()
    (incoming / 'sample').write_text('violet')
    deps = HarnessDeps(cwd_default=Path(tmp_path), toolsets_classes=NoteWorkshop.Toolsets)
    deps.options.cls[PathRead].set_value('alpha')
    deps.options.cls[PathWrite].set_value('beta')
    ctx = RunContext(deps=deps, model=TestModel(), usage=RunUsage())
    group, = deps.toolsets.all
    await CopyNote(ctx=ctx, toolset=group, source='alpha/sample', target='beta/result').run()
    assert (outgoing / 'result').read_text() == 'violet'
    for source, target in [('beta/result', 'beta/second'), ('alpha/sample', 'alpha/second')]:
        with pytest.raises(ValidationError):
            CopyNote(ctx=ctx, toolset=group, source=source, target=target)
        assert not (tmp_path / target).exists()
