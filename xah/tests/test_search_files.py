import asyncio
from types import SimpleNamespace

import pytest
from pydantic_ai import RunContext
from pydantic_ai.usage import RunUsage
from corio import Path
from corio.iterator import ilist
from xah.options.path import PathCwd, PathRead, PathWrite
from xah.toolsets.fs.search import Search, SearcherFiles
from xah.toolsets.fs.toolset import Files


ALL_FILES = {
    "root.md",
    "docs/index.md",
    "docs/tutorials/guide.md",
    "nested/docs/decoy.md",
    "notes.txt",
}
MARKDOWN_FILES = ALL_FILES - {"notes.txt"}
DOCS_FILES = {"docs/index.md", "docs/tutorials/guide.md"}


def context(tmp_path):
    cwd = Path(tmp_path).resolve()
    toolset = Files()
    deps = SimpleNamespace(
        toolsets=ilist([toolset]),
        approval_bridge=None,
        options=ilist([
            PathCwd.from_cwd(cwd=cwd, description="Working directory."),
            PathRead.from_cwd(cwd=cwd, description="Read path."),
            PathWrite.from_cwd(cwd=cwd, description="Write path."),
        ]),
    )
    return RunContext(deps=deps, model=None, usage=RunUsage())


@pytest.fixture
def search_tree(tmp_path):
    contents = {
        "root.md": "needle root",
        "docs/index.md": "needle index",
        "docs/tutorials/guide.md": "needle guide",
        "docs/notes.txt": "needle text",
        "nested/docs/decoy.md": "needle decoy",
        "notes.txt": "needle notes",
    }
    for relative_path, content in contents.items():
        path = Path(tmp_path / relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    return Path(tmp_path)


@pytest.mark.parametrize("root_kind", ["absolute", "relative", "current"])
@pytest.mark.parametrize(
    ("glob", "expected_paths"),
    [
        pytest.param(None, ALL_FILES | {"docs/notes.txt"}, id="no-glob"),
        pytest.param("*", ALL_FILES | {"docs/notes.txt"}, id="star-glob"),
        pytest.param("./*.md", {"root.md"}, id="root-only"),
        pytest.param("*.md", MARKDOWN_FILES, id="basename-glob-recurses"),
        pytest.param("docs/*.md", {"docs/index.md"}, id="anchored-direct-children"),
        pytest.param("docs/**/*.md", DOCS_FILES, id="anchored-recursive-glob"),
    ],
)
def test_file_listing_globs_are_root_relative(
    search_tree,
    monkeypatch,
    root_kind,
    glob,
    expected_paths,
):
    if root_kind == "current":
        monkeypatch.chdir(search_tree)
        search_path = Path(".")
    elif root_kind == "relative":
        search_path = search_tree.relative_to(Path.cwd(), walk_up=True)
    else:
        search_path = search_tree.resolve()

    ctx = context(search_tree)
    tool = Search(
        ctx=ctx,
        toolset=ctx.deps.toolsets.cls[Files],
        path=search_path,
        include=[glob] if glob else [],
    )

    result = asyncio.run(SearcherFiles(tool).run())

    assert {str(file.path) for file in result.files} == expected_paths


@pytest.mark.parametrize('regex', [None, 'needle'])
@pytest.mark.parametrize('base', ['nested', '../sibling'])
def test_result_paths_feed_directly_into_read(tmp_path, regex, base):
    from xah.toolsets.fs.read import Read

    cwd = Path(tmp_path) / 'work'
    cwd.mkdir()
    ctx = context(cwd)
    ctx.deps.options = ilist([
        PathCwd.from_cwd(cwd=cwd, description='Working directory.'),
        PathRead.from_cwd(cwd=cwd.parent, description='Readable workspace.'),
    ])
    tools = ctx.deps.toolsets.cls[Files]
    expected = Path(base) / 'src' / 'sample.py'
    source = cwd / expected
    source.parent.mkdir(parents=True)
    source.write_text('needle')
    search = Search(ctx=ctx, toolset=tools, path=base, include=['src/*.py'], regex=regex)
    result = asyncio.run(search.run())
    path = result.paths[0]
    assert path == expected
    read = Read(ctx=ctx, toolset=tools, path=path)
    assert asyncio.run(read.run()).text == 'needle'


def test_content_search_glob_is_root_relative(search_tree):
    ctx = context(search_tree)
    relative_root = search_tree.relative_to(Path.cwd(), walk_up=True)

    result = asyncio.run(
        Search(
            ctx=ctx,
            toolset=ctx.deps.toolsets.cls[Files],
            path=relative_root,
            regex="needle",
            include=["docs/**/*.md"],
        ).run()
    )

    assert {str(group.path) for group in result.groups} == DOCS_FILES


@pytest.mark.asyncio
async def test_full_search_results_outlive_acp_preview(tmp_path):
    root = Path(tmp_path)
    for i in range(125):
        (root / f'{i}.txt').write_text('needle: ```' + 'x' * 300)
    ctx = context(root)
    tools = ctx.deps.toolsets.cls[Files]
    listing = await Search(ctx=ctx, toolset=tools, path=root).run()
    hits = await Search(ctx=ctx, toolset=tools, path=root, regex='needle').run()
    assert listing.content[0].content.text.startswith('```yaml\n')
    assert hits.content[0].content.text.startswith('````yaml\n')
    assert len(hits.locations) == 100
    assert set(hits.paths) == set(listing.paths) == {Path(f'{i}.txt') for i in range(125)}
    assert all(group.matches[0].line_text.rstrip() == 'needle: ```' + 'x' * 300 for group in hits.groups)


@pytest.mark.asyncio
@pytest.mark.parametrize('regex', [None, 'needle'])
async def test_hidden_paths_and_direct_children(search_tree, regex):
    hidden = {'.root', 'docs/.note', '.cache/item', 'docs/.cache/item'}
    for name in hidden:
        path = search_tree / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('needle')
    (search_tree / 'empty').mkdir()
    ctx = context(search_tree)
    args = dict(ctx=ctx, toolset=ctx.deps.toolsets.cls[Files], path=search_tree, regex=regex)
    visible = await Search(**args).run()
    complete = await Search(**args, exclude=[]).run()
    direct = await Search(**args, include=['./*']).run()
    expected = ALL_FILES | {'docs/notes.txt'}
    immediate = {'root.md', 'notes.txt'}
    if regex is None:
        folders = {'docs', 'nested', 'empty'}
        immediate |= folders
        expected |= folders | {'docs/tutorials', 'nested/docs'}
        hidden |= {'.cache', 'docs/.cache'}
    assert {str(path) for path in visible.paths} == expected
    assert {str(path) for path in complete.paths} == expected | hidden
    assert {str(path) for path in direct.paths} == immediate
    if regex is None:
        assert set(direct.directories) == {Path('docs'), Path('nested'), Path('empty')}
        assert Path('docs/tutorials') in visible.directories
        assert Path('docs/.cache') not in visible.directories
        assert Path('docs/.cache') in complete.directories


def test_search_title_includes_path_glob_and_regex(search_tree):
    ctx = context(search_tree)
    tool = Search(
        ctx=ctx,
        toolset=ctx.deps.toolsets.cls[Files],
        path=search_tree,
        include=["*.py"],
        regex="tool_kind",
    )

    assert tool.title == f"Searching `{search_tree}` for `*.py` containing `tool_kind`"
