from typing import Annotated, TypeVar

_T = TypeVar('_T')
EXPOSED = object()
Exposed = Annotated[_T, EXPOSED]
