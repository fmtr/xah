from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from corio import Path, dm
from xah.toolsets.base.threshold import Threshold

if TYPE_CHECKING:
    from io import TextIOWrapper
    from typing import Iterator


class LineSpan(dm.Base):
    offset: int
    limit: int


class LineText(dm.Base):
    number: int
    text: str


class LineWindow(dm.Base):
    lines: list[LineText] = []
    oversized: list[int] = []
    is_buffer_limited: bool = False


class LineRange(dm.Base):
    text: str
    remaining: int


class LineReader:
    """

    Stream a text file in bounded chunks so oversized lines never materialize.

    """

    CHUNK_SIZE: ClassVar[int] = Threshold.READ_LINE_CHARS + 1

    def __init__(self, path: Path) -> None:
        self.path = path

    def count(self) -> int:
        with self.path.open(errors="replace") as file:
            return sum(1 for _ in self.iterate(file))

    def window(self, span: LineSpan) -> LineWindow:
        window = LineWindow()
        size = 0
        with self.path.open(errors="replace") as file:
            for number, text in self.iterate(file):
                if number <= span.offset:
                    continue
                if number > span.offset + span.limit:
                    break
                if text is None:
                    window.oversized.append(number)
                    continue
                if size + len(text) > Threshold.READ_BUFFER_CHARS:
                    window.is_buffer_limited = True
                    break
                size += len(text)
                window.lines.append(LineText(number=number, text=text))
        return window

    def line_range(self, number: int, span: LineSpan) -> LineRange | None:
        with self.path.open(errors="replace") as file:
            if not self.seek(file, number):
                return None
            return self.read_range(file, span)

    @staticmethod
    def iterate(file: TextIOWrapper) -> Iterator[tuple[int, str | None]]:
        number = 0
        while True:
            chunk = file.readline(LineReader.CHUNK_SIZE)
            if not chunk:
                return
            number += 1
            if not LineReader.is_partial(chunk):
                yield number, chunk.rstrip("\r\n")
                continue
            LineReader.drain(file)
            yield number, None

    @staticmethod
    def seek(file: TextIOWrapper, number: int) -> bool:
        for _ in range(number - 1):
            chunk = file.readline(LineReader.CHUNK_SIZE)
            if not chunk:
                return False
            while LineReader.is_partial(chunk):
                chunk = file.readline(LineReader.CHUNK_SIZE)
        return True

    @staticmethod
    def read_range(file: TextIOWrapper, span: LineSpan) -> LineRange | None:
        pieces: list[str] = []
        size = 0
        end = span.offset + span.limit
        while True:
            chunk = file.readline(LineReader.CHUNK_SIZE)
            if not chunk:
                if not size:
                    return None
                break
            is_final = not LineReader.is_partial(chunk)
            if is_final:
                chunk = chunk.rstrip("\r\n")
            start = size
            size += len(chunk)
            if start < end and size > span.offset:
                pieces.append(chunk[max(span.offset - start, 0):end - start])
            if is_final:
                break
        return LineRange(text="".join(pieces), remaining=max(size - end, 0))

    @staticmethod
    def drain(file: TextIOWrapper) -> None:
        chunk = file.readline(LineReader.CHUNK_SIZE)
        while LineReader.is_partial(chunk):
            chunk = file.readline(LineReader.CHUNK_SIZE)

    @staticmethod
    def is_partial(chunk: str) -> bool:
        return len(chunk) > Threshold.READ_LINE_CHARS and not chunk.endswith("\n")
