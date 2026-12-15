from collections.abc import Callable
from contextlib import AbstractContextManager

type Transaction = Callable[[], AbstractContextManager[None]]
