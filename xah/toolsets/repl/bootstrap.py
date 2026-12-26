class _ToolRef:
    def __init__(self, name, doc):
        self._name = name
        self._doc = doc

    def info(self):
        return self._doc

    def __repr__(self):
        return f'<tool {self._name}>'


class _Group:
    def __init__(self, doc):
        self._doc = doc

    def info(self):
        return self._doc

    def __repr__(self):
        return '<tool group>'


class _Catalog:
    def __init__(self, namespaces):
        self._namespaces = namespaces

    def list(self):
        return self._namespaces

    def __repr__(self):
        return f'<tools {", ".join(self._namespaces)}>'
