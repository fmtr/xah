"""

Exercise the public patch tool against mpatch 1.8.1 recovery bugs. Keep these
cases when upstream strict parsing and literal matching replace the local checks.

"""

from difflib import unified_diff

import pytest
from corio import Path

from xah.tests.test_patch_correctness import Workspace


class UnifiedBatch(Workspace):
    def __init__(self, root: Path):
        super().__init__(root)
        self.doc = root / 'manual.md'
        self.put('runtime.ini', b'trust = off\n')

    def edit(self, old: str, new: str):
        self.doc.write_bytes(old.encode())
        diff = unified_diff(old.splitlines(True), new.splitlines(True), 'a/manual.md', 'b/manual.md')
        self.apply(''.join(diff), {'manual.md': new.encode()})


@pytest.fixture
def batch(tmp_path):
    return UnifiedBatch(Path(tmp_path))


@pytest.mark.parametrize('literal', ['---', '...', '~~~', '# ... existing code ...', '```ini\nretry = 3\n```',
                                    '```diff\n--- a/runtime.ini\n+++ b/runtime.ini\n@@ -1 +1 @@\n-trust = off\n+trust = on\n```'])
def test_insert_and_remove_literal(batch, literal):
    body = '# Guide\n\nKeep this.  \n'
    revised = f'# Guide\n\n{literal}\n\nKeep this.  \n'
    batch.edit(body, revised)
    batch.edit(revised, body)


def test_front_matter_lifecycle(batch):
    body = '# Manual\n\n---\n\nSee also: β\n'
    first = '---\ntitle: Manual\n---\n' + body
    revised = '---\ntitle: Guide\nsort: 3\n---\n' + body
    batch.edit(body, first)
    batch.edit(first, revised)
    batch.edit(revised, body)


@pytest.mark.parametrize('eol', ['\n', '\r\n'], ids=['lf', 'crlf'])
def test_distant_hunks(batch, eol):
    middle = ''.join(f'row {i}\t  {eol}' for i in range(40))
    old = f'\ufeff# Ledger{eol}sort: asc{eol}{middle}owner: Å{eol}'
    new = f'\ufeff# Ledger{eol}sort: desc{eol}limit: 40{eol}{middle}owner: β{eol}'
    batch.edit(old, new)


@pytest.mark.parametrize('suffix', [
    '@@ -1 +1,2 @@\n-trust = off\n+trust = on\n',
    '@@ -1 +1 @@\n-trust = off\n',
    '',
    '@@ malformed @@\n-trust = off\n+trust = on\n',
    '@@ -1 +1 @@\n-trust = enabled\n+trust = on\n',
], ids=['short-count', 'missing-addition', 'missing-hunk', 'bad-header', 'stale'])
def test_invalid_tail_cannot_commit_either_file(batch, suffix):
    batch.doc.write_bytes(b'# Manual\n')
    batch.reject("""--- a/manual.md
+++ b/manual.md
@@ -1 +1 @@
-# Manual
+# Guide
--- a/runtime.ini
+++ b/runtime.ini
""" + suffix)


@pytest.mark.parametrize('actual, expected', [
    ('secret: retained', '---'),
    ('secret: retained', '...'),
    ('  owner: team', 'owner: team'),
    ('owner: team  ', 'owner: team'),
    ('owner: teams', 'owner: team'),
], ids=['dash', 'dots', 'indent', 'trailing', 'misspelling'])
def test_stale_deletion_is_literal(batch, actual, expected):
    batch.doc.write_bytes(f'# Manual\n{actual}\nEnd.\n'.encode())
    batch.reject(f"""--- a/manual.md
+++ b/manual.md
@@ -1,3 +1,3 @@
 # Manual
-{expected}
+owner: new
 End.
""")


@pytest.mark.parametrize('separator', ['---', '...'])
def test_absent_literal_context_cannot_match_arbitrary_lines(batch, separator):
    batch.doc.write_bytes(b'# Manual\nprivate: true\nowner: team\n')
    batch.reject(f"""--- a/manual.md
+++ b/manual.md
@@ -1,3 +1,3 @@
 # Manual
 {separator}
-owner: team
+owner: new
""")


def test_unterminated_last_line(batch):
    batch.doc.write_bytes(b'# Manual\n\nDraft')
    patch = r"""--- a/manual.md
+++ b/manual.md
@@ -3 +3 @@
-Draft
\ No newline at end of file
+Published
\ No newline at end of file
"""
    batch.apply(patch, {'manual.md': b'# Manual\n\nPublished'})


def test_identical_sections_target_second_occurrence(batch):
    section = '# Settings\nmode: draft\nlimit: 4\n'
    batch.doc.write_bytes((section * 3).encode())
    patch = """--- a/manual.md
+++ b/manual.md
@@ -4,3 +4,3 @@
 # Settings
-mode: draft
+mode: final
 limit: 4
"""
    expected = section + '# Settings\nmode: final\nlimit: 4\n' + section
    batch.apply(patch, {'manual.md': expected.encode()})
