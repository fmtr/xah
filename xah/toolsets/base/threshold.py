from enum import IntEnum


class Threshold(IntEnum):
    """

    Size and cost ceilings applied to tool inputs and outputs.

    """

    LOCATION_FILE_BYTES = 200_000
    READ_LINE_CHARS = 20_000
    READ_BUFFER_CHARS = 100_000
    LOADED_FILE_BYTES = 200_000
    DIFF_CHARS = 20_000
    CELL_CODE_CHARS = 64_000
    CELL_OUTPUT_CHARS = 20_000
    CELL_TOOL_CALLS = 32
    CELL_COMPUTE_SECONDS = 1
    REPL_MEMORY_BYTES = 32 * 1024**2
    REPL_RECURSION_DEPTH = 100
