"""
Small internal framework for making parsers for source records.
"""


def col(name: str) -> dict[str, str]:
    """Prepare field metadata for source record dataclass-based parsers."""

    return {"column": name}
