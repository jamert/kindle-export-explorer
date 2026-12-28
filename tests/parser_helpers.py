"""Access the dictionary-level parser interfaces in tests."""

from kindle_export_explorer.parser import CSVParser, JSONParser, parser_for


def csv_parser_for[T](record_type: type[T]) -> CSVParser[T]:
    parser = parser_for(record_type)
    assert isinstance(parser, CSVParser)
    return parser


def json_parser_for[T](record_type: type[T]) -> JSONParser[T]:
    parser = parser_for(record_type)
    assert isinstance(parser, JSONParser)
    return parser
