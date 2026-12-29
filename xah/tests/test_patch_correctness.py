import asyncio
from difflib import unified_diff
from random import Random

import pytest
from corio import Path
from pydantic import ValidationError
from pydantic_ai import ModelRetry

from xah.tests.test_fs import context, make
from xah.toolsets.fs.patch import Patch


class Workspace:
    def __init__(self, root: Path):
        self.root = root
        self.ctx = context(root)

    def put(self, name: str, data: bytes) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def files(self) -> dict[str, bytes]:
        return {
            path.relative_to(self.root).as_posix(): path.read_bytes()
            for path in self.root.rglob('*') if path.is_file()
        }

    def apply(self, patch: str, expected: dict[str, bytes]):
        before = self.files()
        result = asyncio.run(make(Patch, self.ctx, patch=patch).run())
        assert self.files() == before | expected
        assert sorted(result.paths) == sorted(self.root / name for name in expected)

    def reject(self, patch: str):
        before = self.files()
        with pytest.raises((ValidationError, ModelRetry)):
            asyncio.run(make(Patch, self.ctx, patch=patch).run())
            assert self.files() == before
        assert self.files() == before


@pytest.fixture
def workspace(tmp_path):
    return Workspace(Path(tmp_path).resolve())


@pytest.mark.parametrize('mode', ['prepend', 'revise', 'remove'])
def test_front_matter_round_trip(workspace, mode):
    name = 'guides/release.md'
    heading = '# Release notes\n'
    body = "\nKeep two spaces here.\x20\x20" + """

---

```yaml
---
channel: nightly
---
```

[artifacts]: ../out/a%20b
"""
    original = """---
title: Release notes
channel: nightly
---
"""
    revised = """---
title: 'Release notes: β'
channel: stable
redirects:
  - /news/
---
"""
    old = ('' if mode == 'prepend' else original) + heading
    new = ('' if mode == 'remove' else revised) + heading
    workspace.put(name, (old + body).encode())
    patch = ''.join(unified_diff(old.splitlines(True), new.splitlines(True), f'a/{name}', f'b/{name}'))
    workspace.apply(patch, {name: (new + body).encode()})


def test_fenced_diff_is_data_not_a_second_target(workspace):
    workspace.put('runtime.ini', b'trust = off\n')
    name = 'manual.md'
    intro = '# Migration\n\n'
    old = 'Example pending.\n'
    new = """```diff
--- a/runtime.ini
+++ b/runtime.ini
@@ -1 +1 @@
-trust = off
+trust = on
```
"""
    workspace.put(name, (intro + old).encode())
    patch = ''.join(unified_diff((intro + old).splitlines(True), (intro + new).splitlines(True), f'a/{name}', f'b/{name}'))
    workspace.apply(patch, {name: (intro + new).encode()})


def test_interleaved_blocks_change_only_selected_sections(workspace):
    config = b'[preview]\nretry = 2\nbackoff = 5\n\n[stable]\nretry = 2\nbackoff = 5\n\n[archive]\nretry = 2\nbackoff = 5\n'
    workspace.put('etc/policy.ini', config)
    workspace.put('docs/policy.ini', config)
    workspace.put('NOTES.md', b'# Policy\n\nPending review.\n')
    patch = """--- a/etc/policy.ini
+++ b/etc/policy.ini
@@ -5,3 +5,4 @@
 [stable]
-retry = 2
+retry = 4
+jitter = true
 backoff = 5
--- a/NOTES.md
+++ b/NOTES.md
@@ -3 +3 @@
-Pending review.
+Stable retries now use jitter.
--- a/etc/policy.ini
+++ b/etc/policy.ini
@@ -9,3 +10,2 @@
 [archive]
-retry = 2
-backoff = 5
+retry = 0
"""
    expected = config.split(b'[stable]')[0] + b'[stable]\nretry = 4\njitter = true\nbackoff = 5\n\n[archive]\nretry = 0\n'
    workspace.apply(patch, {'etc/policy.ini': expected, 'NOTES.md': b'# Policy\n\nStable retries now use jitter.\n'})


@pytest.mark.parametrize('eol', [b'\n', b'\r\n'], ids=['lf', 'crlf'])
@pytest.mark.parametrize('tail', [True, False], ids=['terminated', 'unterminated'])
def test_interior_edit_preserves_unrelated_bytes(workspace, eol, tail):
    lines = [b'\xef\xbb\xbf# generated', b'build:', b'\t@make build  ', b'', b'clean:', b'\trm -f *.o']
    if tail:
        lines.append(b'')
    workspace.put('Makefile', eol.join(lines))
    patch = """--- a/Makefile
+++ b/Makefile
@@ -5 +5,2 @@
+.PHONY: clean
 clean:
"""
    lines.insert(4, b'.PHONY: clean')
    workspace.apply(patch, {'Makefile': eol.join(lines)})


def test_reject_aider_containing_executable_example(workspace):
    """

    mpatch 1.8.1 auto-detection used to execute the example against runtime.ini.

    """
    workspace.put('manual.md', b'Pending.\n')
    workspace.put('runtime.ini', b'trust = off\n')
    workspace.reject("""manual.md
<<<<<<< SEARCH
Pending.
=======
```diff
--- a/runtime.ini
+++ b/runtime.ini
@@ -1 +1 @@
-trust = off
+trust = on
```
>>>>>>> REPLACE
""")


@pytest.mark.parametrize('example', ['    retry = 3', '```ini\n[queue]\nretry = 3\n```'], ids=['indented', 'fenced'])
def test_repeated_edits_preserve_adjacent_sections(workspace, example):
    rng = Random(82651)
    name = 'services.md'
    sections = [f'## Service {i}\n\nRetries: 3\n\n' for i in range(8)]
    original = ''.join(sections).encode()
    workspace.put(name, original)
    workspace.put('archive/services.md', original)
    order = list(range(len(sections)))
    for revision in range(4):
        rng.shuffle(order)
        for index in order:
            before = ''.join(sections)
            heading = f'## Service {index}\n\n'
            retries = rng.randrange(4, 20)
            details = [
                f'Retries: {retries}\n\nDelay: 2s\n\n',
                example + '\n\n',
                '',
                'Retries: 3\n\n',
            ]
            new = heading + details[revision]
            sections[index] = new
            after = ''.join(sections)
            diff = unified_diff(before.splitlines(True), after.splitlines(True), f'a/{name}', f'b/{name}')
            patch = ''.join(diff)
            workspace.apply(patch, {name: after.encode()})
    assert (workspace.root / name).read_bytes() == original


@pytest.mark.parametrize('literal', ['---', '+++', '@@', '--- draft', '+++ draft', '========', '```ini\nretry = 3\n```'])
def test_literal_line_between_paragraphs_survives_insertion(workspace, literal):
    workspace.put('notes.md', b'# Preview\n\nPending.\n')
    replacement = f'First paragraph.\n\n{literal}\n\nSecond paragraph.\n'
    diff = unified_diff(['Pending.\n'], replacement.splitlines(True), 'a/notes.md', 'b/notes.md')
    patch = ''.join(diff)
    workspace.apply(patch, {'notes.md': b'# Preview\n\n' + replacement.encode()})


def test_stale_late_edit_rolls_back_creation_and_existing_edit(workspace):
    workspace.put('manifest.ini', b'[assets]\ncount = 1\n')
    workspace.put('index.md', b'# Catalog\n\nRevised independently.\n')
    patch = """--- /dev/null
+++ b/entry.md
@@ -0,0 +1 @@
+# New entry
--- a/manifest.ini
+++ b/manifest.ini
@@ -1,2 +1,2 @@
 [assets]
-count = 1
+count = 2
--- a/index.md
+++ b/index.md
@@ -3 +3 @@
-No entries yet.
+[Entry](entry.md)
"""
    workspace.reject(patch)
