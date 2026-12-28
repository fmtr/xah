display = print


def _show(value: object) -> None:
    """

    Print a cell expression result, skipping None.

    """
    if value is not None:
        print(value)
