import asyncio

from corio import Path

from xah.tests.test_fs import context, make
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.fs.lines import LineReader, LineSpan
from xah.toolsets.fs.read import Read
from xah.toolsets.fs.read_line import ReadLine


def test_missing_line_is_not_an_empty_line(tmp_path):
    path = Path(tmp_path / 'lines.txt')
    path.write_text('\n')
    reader = LineReader(path)
    span = LineSpan(offset=0, limit=1)
    assert reader.line_range(1, span).text == ''
    assert reader.line_range(2, span) is None


def test_read_supports_negative_offsets(tmp_path):
    path = Path(tmp_path / "lines.txt")
    path.write_text("one\ntwo\nthree\nfour\n")
    ctx = context(tmp_path)

    result = asyncio.run(make(Read, ctx, path="lines.txt", offset=-2, limit=2).run())

    assert [line.number for line in result.lines] == [3, 4]
    assert result.text == "three\nfour"


def test_read_line_pages_long_lines(tmp_path):
    body = "0123456789abcdefghijklmnopqrstuvwxyz" * 400
    path = Path(tmp_path / "long.txt")
    path.write_text(f"{body}\n")
    ctx = context(tmp_path)

    result = asyncio.run(
        make(ReadLine, ctx, path="long.txt", line_number=1, offset=10, limit=10).run(),
    )

    assert result.line_number == 1
    assert result.text == "abcdefghij"
    assert result.remaining == len(body) - 20


def test_read_line_reports_no_remaining_at_the_end_of_the_line(tmp_path):
    path = Path(tmp_path / "tail.txt")
    path.write_text("abcdef\n")
    ctx = context(tmp_path)

    result = asyncio.run(
        make(ReadLine, ctx, path="tail.txt", line_number=1, offset=3, limit=10).run(),
    )

    assert result.text == "def"
    assert result.remaining == 0


def test_read_line_accepts_short_lines(tmp_path):
    path = Path(tmp_path / "short.txt")
    path.write_text("brief\n")
    ctx = context(tmp_path)

    result = asyncio.run(make(ReadLine, ctx, path="short.txt", line_number=1).run())

    assert result.text == "brief"
    assert result.remaining == 0


def test_read_line_pages_far_into_a_line_over_the_line_limit(tmp_path):
    body = "".join(str(number % 10) for number in range(1_000_000))
    path = Path(tmp_path / "huge.txt")
    path.write_text(f"{body}\n")
    ctx = context(tmp_path)

    result = asyncio.run(
        make(ReadLine, ctx, path="huge.txt", line_number=1, offset=900_000, limit=20).run(),
    )

    assert result.text == body[900_000:900_020]
    assert result.remaining == len(body) - 900_020


class SizedFile:
    """

    A file object that records every readline size it is asked for.

    """

    def __init__(self, text: str) -> None:
        self.text = text
        self.position = 0
        self.sizes: list[int] = []

    def readline(self, size: int) -> str:
        self.sizes.append(size)
        chunk = self.text[self.position:self.position + size]
        self.position += size
        return chunk


def test_line_reader_iterates_huge_lines_in_bounded_chunks():
    file = SizedFile("q" * (1024 * 1024))

    lines = list(LineReader.iterate(file))

    assert lines == [(1, None)]
    assert max(file.sizes) <= Threshold.READ_LINE_CHARS + 1


def test_line_reader_slices_huge_lines_in_bounded_chunks():
    body = "r" * (1024 * 1024)
    file = SizedFile(f"{body}\n")

    line_range = LineReader.read_range(file, LineSpan(offset=900_000, limit=30))

    assert line_range.text == body[900_000:900_030]
    assert line_range.remaining == len(body) - 900_030
    assert max(file.sizes) <= Threshold.READ_LINE_CHARS + 1
