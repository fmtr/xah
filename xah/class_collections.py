from collections.abc import Callable, Sequence

from corio.function import ccp
from corio.iterator import ilist


def classes(function: Callable[[type], Sequence[type]]) -> ccp:
    """

    Turn a class-derivation function into a cached class property.

    """
    @ccp
    def declaration(cls) -> ilist[type]:
        return ilist(function(cls))

    return declaration
