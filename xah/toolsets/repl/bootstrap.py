class _ToolRef:
    """

    REPL handle on one exposed tool, answering ``.info()``.

    """

    def __init__(self, name: str, doc: str) -> None:
        """

        Hold the tool's name and info text.

        """
        self._name = name
        self._doc = doc

    def info(self) -> str:
        """

        Return the tool's usage documentation.

        """
        return self._doc

    def __repr__(self) -> str:
        """

        Show the tool handle's name.

        """
        return f'<tool {self._name}>'


class _Group:
    """

    REPL handle on one tool group, answering ``.info()``.

    """

    def __init__(self, doc: str) -> None:
        """

        Hold the group's info text.

        """
        self._doc = doc

    def info(self) -> str:
        """

        Return the group's usage documentation.

        """
        return self._doc

    def __repr__(self) -> str:
        """

        Show that this is a tool group handle.

        """
        return '<tool group>'


class _Catalog:
    """

    REPL handle on the exposed tool namespaces.

    """

    def __init__(self, namespaces: list[str]) -> None:
        """

        Hold the exposed namespace names.

        """
        self._namespaces = namespaces

    def list(self) -> list[str]:
        """

        List the available tool namespaces.

        """
        return self._namespaces

    def __repr__(self) -> str:
        """

        Render the available namespaces for the cell preamble.

        """
        return f'<tools {", ".join(self._namespaces)}>'
