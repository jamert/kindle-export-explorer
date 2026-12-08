"""
Small internal framework for making parsers for source records.
"""

from collections.abc import Callable, Mapping


def field[T](row: Mapping[str, object], f: Callable[[str], T]) -> Callable[[str], T]:
    """Convert the requested cell to text, using empty text for absent values."""

    def read(name: str) -> T:
        value = row.get(name)
        return f("" if value is None else str(value))

    return read
