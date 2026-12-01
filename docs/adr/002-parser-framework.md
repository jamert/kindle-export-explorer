# ADR 002: Parser Framework

- **Status**: Planned
- **Date**: 2026-10-17

# Context

## Target operations

The datasets used in the application are mostly in the CSV format, with the only exception of `Digital.Content.Ownership` dataset which uses JSON format for its records.

List of operations we need to support to handle CSV-sourced dictionaries:
- select a field by its name;
- convert to Python type, like `datetime`;
- possibly convert to more narrow type, like `ASIN` which is a string of specific shape, or even `BookASIN` to distinguish from `SeriesASIN`;
- drop records which do not have meaningful information, like empty string or `"none"`;
- or convert such fields to `None`, if other fields are still have valuable retrievable information;
- take part of the original string, or split one field into several, like `"urn:collection:1:asin-B0CLKVTH4B"` or `"Leonardo B088ZH3657"`;
- mapping final value to field in target struct.

That should allow for declarative specification of parser converting raw dict to typed struct.

Extra operations for JSON fields:
- retrieving value using chain of names
- selecting *one* specific dict from list of dicts (like selecting first `Download` right)

It doesn't look like much, but maybe it would make sense to actually make one JSON parser explicitly without extra framework.

Some of the operations could be combined, like type conversion could be combined with normalization (taking part of the original string).

## Possible shapes

I'd like to maintain a separation between record and its parser.
That means that correspondence of record definition and parser result must be enforced somehow.