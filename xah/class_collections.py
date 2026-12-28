from collections.abc import Callable, Sequence

from corio.function import ccp
from corio.iterator import ilist


def classes(function: Callable[[type], Sequence[type]]) -> ccp:
    """

    Turn a class-derivation function into a cached class property.

    """
    @ccp
    def declaration(cls) -> ilist[type]:
        """

        Cached list of classes derived for this class.

        """
        return ilist(function(cls))

    return declaration
