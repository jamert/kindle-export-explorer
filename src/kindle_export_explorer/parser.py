"""
Small internal framework for making parsers for source records.
"""

from collections.abc import Callable, Mapping


def field[T](row: Mapping[str, object], f: Callable[[object], T]) -> Callable[[str], T]:
    return lambda name: f(row.get(name))
