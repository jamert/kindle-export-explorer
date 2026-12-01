# ADR 002: Parser Framework — Questions and Answers

**Introduction.**
This document records the parser-framework discussion supporting [ADR 001: Explicit Source Records](001-explicit-source-records.md).
The questions below summarize topics discussed in conversation rather than quoting the conversation verbatim.
The framework is not implemented; all DSL examples are proposed syntax.
Decisions record the direction explicitly selected in the discussion; hypotheses and open questions identify unresolved details.
The final ADR remains separate in [002-parser-framework.md](002-parser-framework.md).

**Q1. What responsibility belongs to the parser framework, source-file parsers, and domains?**

**A1.**
The intended dependency direction is:

```text
books / acquisitions / reading
              ↓
      source-file parsers
              ↓
        parser framework
```

The framework provides reusable navigation, selection, conversion, construction, and error-handling mechanisms without Kindle-specific knowledge.
Source-file parsers declare how one record from a particular dataset becomes a typed source record.
Their transformations may omit fields, convert types, or split and combine fields within that record.
Cross-dataset joins, metadata precedence, and canonical ownership classification remain domain responsibilities.
Concrete module names and the placement of file discovery and CSV/JSON decoding are not settled.

[ADR 001](001-explicit-source-records.md) defines the source-record boundary:

> A source record definition allows transformation of original fields, including omitting some of the original fields and splitting or combining original fields.
> But it prohibits some operations, like joins and enrichment using other datasets.

**Decision 1.**
Introduce a reusable parser-framework module beneath dataset-specific source-file parsers, with domain modules depending on those source-file parsers.

**Q2. Which declaration styles were considered?**

**A2.**

| Style | Benefit | Trade-off |
| --- | --- | --- |
| Field-specification mapping | Compact description of output fields and extraction rules | String-based output names and dynamic construction weaken static checking |
| Dataclass metadata or `Annotated` | Parsing rules sit beside field definitions | Nested selection requires extra machinery, and type annotations do not verify the metadata's output |
| Typed extraction expressions with an explicit constructor | Reusable paths and normal checked dataclass construction | Requires carefully typed expression and conversion APIs |
| Typed parser combinators | Composable decoding and intermediate typed values | Constructor combination can require overloads or extra intermediate records |

The discussion moved toward lazy extraction expressions with JSONata-like selection.
The API for assembling a complete source record remains open.
An explicit dataclass constructor was proposed to retain ordinary Pyright checks, but was not selected as a final requirement.

**Q3. Which existing libraries and languages provide useful inspiration?**

**A3.**
[Elm JSON Decode Pipeline](https://github.com/NoRedInk/elm-json-decode-pipeline) demonstrates typed decoder composition and constructor assembly:

> Use pipelines to build JSON Decoders in Elm.

The useful idea is a decoder parameterized by its output type, with navigation and conversion composed before construction.
Elm's curried constructor syntax should not be copied directly without checking whether Python typing can express it cleanly.

[glom](https://glom.readthedocs.io/en/latest/streaming.html) provides Python-native transformation specifications and chained selection:

> Iter() also has many useful methods which can be chained to compose a stream processing pipeline.

Its extraction and scope mechanisms are useful ergonomic references, but arbitrary dynamic specifications do not by themselves establish dataclass field types for Pyright.

[JSONata predicates](https://docs.jsonata.org/predicate) provide concise nested selection:

> At any step in a location path, the selected items can be filtered using a predicate.

The motivating expression is:

```jsonata
$download := (rights[rightType = "Download"])[0];
$content := (
  $download.consumptions[resourceItemType = "Content"]
)[0];
```

JSONata's syntax inspired the selected direction, but adopting JSONata as an expression-string interpreter was not proposed as the implementation decision.
Serde and Pydantic were also considered for aliases, defaults, and conversion hooks; Scala Chimney was considered for typed, fallible record transformations.
Those approaches are less directly focused on selecting nested list entries from untrusted dictionaries.

**Q4. How should JSONata-like selection translate into Python?**

**A4.**
Navigation and indexing should construct lazy parser expressions rather than access source data immediately.
Reusable bindings express selection relative to an already-selected object:

```python
download = root["rights"].where(rightType="Download")[0]
content = download["consumptions"].where(resourceItemType="Content")[0]
```

Here, `[0]` builds an expression selecting the first matching array element in source order.
The Content selection stays within the selected Download right rather than searching consumptions across every right.
The `.where(...)` spelling is a proposal that avoids Python's complications around overloaded comparisons and Boolean operators.
Its exact spelling is not decided.

**Decision 2.**
Use lazy, composable navigation expressions, including indexing that builds selection expressions instead of immediately raising Python indexing errors.

**Q5. Where should required versus optional behavior be configured?**

**A5.**
Configure absence handling at the terminal or near-terminal conversion rather than requiring optional markers on intermediate selections.
The considered spellings are:

```python
content["startDate"].timestamp_optional()
content["startDate"].timestamp(optional=True)
```

With the keyword form, a complete example is:

```python
download = root["rights"].where(rightType="Download")[0]
content = download["consumptions"].where(resourceItemType="Content")[0]

acquired_at = download["acquiredDate"].timestamp()
download_started_at = content["startDate"].timestamp(optional=True)
```

The optional terminal can tolerate an absent intermediate selection and return `None` without subsequent accessors failing.
This allows the same intermediate expression to be used by required and optional fields.
Whether explicit JSON `null` is treated identically to absence still needs a precise contract.

**Decision 3.**
Required versus optional behavior belongs at terminal or near-terminal calls and governs absence along the selected path.
The choice between separate optional methods and an `optional=True` argument remains open.

**H1. Missing data should remain distinguishable from malformed data.**

_Assumption_.
An internal missing-value sentinel can preserve absence through navigation without conflating it with explicit JSON `null` or a conversion error.
The proposed behavior is:

| Condition | Required timestamp | Optional timestamp |
| --- | --- | --- |
| Absent key, no match, or out-of-range index | Error | `None` |
| Explicit JSON `null` | Error | `None` |
| Wrong container type | Error | Error |
| Invalid timestamp string | Error | Error |
| Valid timestamp | `datetime` | `datetime` |

This table is a proposed contract, not verified framework behavior.
In particular, the treatment of null-valued intermediate containers needs confirmation.

**Q6. How can this design preserve strict typing?**

**A6.**
Navigation through untrusted dictionaries cannot establish a field's final Python type without validation.
Conversion terminals should establish that type, while record construction should preserve it.
The proposed contracts are:

```text
timestamp()                → Expression[datetime]
timestamp(optional=True)   → Expression[datetime | None]
text()                     → Expression[str]
```

Literal-sensitive overloads could express the keyword form; separate optional methods would have simpler individual signatures.
A typed evaluator could expose `read(Expression[T]) -> T` for explicit construction.
No implementation or Pyright verification has yet established these APIs.
Adding `Any` merely to bypass static checking is not an acceptable implementation strategy under the repository instructions.

**Q7. Must ownership parsing preserve all Download rights and Content consumptions?**

**A7.**
The existing book parser selects the first Download right and first Content consumption.
The existing acquisition parser iterates over Download rights, but that implementation difference does not establish that later entries contain useful additional information.

[Book parsing](../../src/kindle_export_explorer/books.py), `_process_digital_ownership_records`:

```python
download_right = download_rights[0]
content_download_start_date = content_consumptions[0]["startDate"]
```

[Acquisition parsing](../../src/kindle_export_explorer/acquisitions.py), `_assemble_acquisition_records`:

```python
for right_value in rights:
```

_Assumption_.
The first Download right and first Content consumption provide sufficient information for the intended source record.
This is the working selection rule for DSL design, not a verified claim that later matches are always equivalent.
No additional preservation layer should be justified solely by the acquisition parser's current loop.

**Q8. Which questions remain before implementation?**

- What is the exact filtering syntax, and how are missing or malformed predicate fields handled?
- Does optional conversion accept explicit JSON `null`, including null-valued intermediate containers?
- Which missing-value conventions, such as blank CSV cells, are applied by each conversion?
- How are intentional record rejection and malformed input distinguished?
- Where is a required Download-right check expressed when all consuming fields are optional?
- What is the source-record construction API, and can Pyright verify all constructor arguments?
- Are shared selections evaluated once per input record, and how is evaluation state isolated between records?
- Which source file, row, field path, and selected index are included in errors?
- Do representative exports contain meaningful differences between multiple matching rights or consumptions?

**Interim summary.**
The selected direction is a separate framework for lazy, reusable navigation expressions beneath dataset-specific parsers.
JSONata-like selection is the main syntactic inspiration, with conversion terminals controlling required versus optional behavior.
The construction API, exact null and error semantics, rejection policy, and typing implementation remain open.
Before claiming support, automated tests should cover missing ancestors, empty selections, multiple matches, nulls, malformed shapes, invalid conversions, and typed record construction.

**Q9. Is there any records amongst used datasets which need operations that we didn't discuss?**
It seems like all of the datasets use CSV as storage format, which limits complexity.
So operations like 'filter subitems of specific type and take the first one' seem useful only for JSON-based `Digital.Content.Ownership`.

**A9.**
Among the export datasets currently consumed by book, acquisition, and reading reconstruction, `Digital.Content.Ownership` is the only JSON source.
The remaining consumed datasets are read as CSV rows.
Nested array filtering and first-match selection are therefore only needed for ownership in the current implementation.
This finding concerns consumed fields, not every field or dataset present in an export.

CSV limits structural nesting, but individual cells still contain encoded structures and nontrivial value formats.
The following requirements need more than field access and scalar timestamp conversion:

| Dataset / field | Existing operation | Implication for the framework |
| --- | --- | --- |
| `UserUniqueTitlesCompleted.asin_date_and_content_type` | Split one cell into ASIN, completion date, and completion type; reject invalid encodings | A typed custom parser whose result can populate several fields |
| `CustomerRelationshipIndex.Series Title` | Extract an optional trailing series ASIN, keeping the whole title when no suffix matches | Conditional parsing with a fallback, producing a structured value |
| `CustomerRelationshipIndex` / `CollectionRightsDatastore` series fields | Combine title, optional ASIN, and parsed position into series metadata | Construction of a nested value from several columns of the same row |
| `CollectionRightsDatastore.item-ASIN` | Remove `urn:collection:1:asin-` when present | A reusable dataset-specific normalization function |
| Reading-session numeric fields | Accept decimal-form numeric strings such as `299500.0` as integers | An explicit numeric-conversion policy rather than a bare `int(text)` |
| Text fields across datasets | Strip whitespace and normalize markers such as `Not Available` | A configurable normalization policy distinct from absent-key handling |

[Reading implementation](../../src/kindle_export_explorer/reading.py), `_parse_completion_key`, demonstrates the compound-cell case:

```python
parts = clean(value).split("_", 2)
# After validating the number of parts and required values:
asin, date_text, completion_type = parts
return asin, date.fromisoformat(date_text), completion_type
```

The split is bounded so the final component can retain further underscores.
An invalid completion encoding currently causes the row to be skipped.
The same module's `_parse_int` uses `int(float(number))`, which also truncates fractional values; preserving or tightening that behavior needs an explicit decision.
[Test coverage](../../tests/test_reading.py), `test_collects_source_records_by_canonical_key`, includes `299500.0`, a valid compound completion key, and an invalid completion key.
It asserts an integer duration from a device-session field, the completion date and type, and exclusion of the invalid completion row.
The decimal-form insights duration is exercised but its parsed numeric value is not directly asserted.

[Book implementation](../../src/kindle_export_explorer/books.py), `split_series_title_and_asin`, demonstrates conditional extraction rather than unconditional splitting:

```python
match = _SERIES_TITLE_WITH_ASIN.fullmatch(title)
if match is None:
    return title, None
return match.group("title"), match.group("asin")
```

The pattern specifically recognizes a trailing `B[0-9A-Z]{9}` identifier, so arbitrary final words must remain part of the title.
The same file contains `clean_item_asin`, missing-marker normalization in `clean`, and assembly of series fields in the catalog.
Those local transformations can move to source parsing without moving cross-dataset metadata precedence there.

Conditional interpretation also exists, but does not necessarily require new navigation operators.
For example, Whispersync uses ASIN when present and otherwise permits `Non ASIN` as a document identifier only for `ContentType == PDOC`.
Constructing the canonical key can remain a domain responsibility while a source record preserves the relevant fields.
Likewise, identifying the default Cloud Drive notice from provider and filename is a classification rule, not nested data traversal.

The recommended addition is a typed custom-transformation hook and a way to construct structured values from one or several parsed fields.
A `.map(function)`-style operation could cover compound-cell parsing, regex-based extraction, and identifier normalization without adding a dedicated DSL operator for each encoding.
Multi-column construction still needs a separate composition mechanism or an explicit Python constructor.
The exact custom-parser result and error contracts remain open, especially the distinction between an optional value, an invalid field, and a rejected record.

No additional collection-navigation primitive beyond the ownership example is demonstrated by the currently consumed datasets.
The main remaining requirements are value transformation, structured construction, normalization, and explicit failure policies.

**Q10. Is there any example of combining fields in the app?**

**A10.**
There are examples in domain assembly, but they do not establish a requirement for multi-field composition in source parsing.

[Book implementation](../../src/kindle_export_explorer/books.py), `_process_collection_rights_datastore_records`, passes three columns from one CSV row into series metadata:

```python
record.metadata.set_series(
    row.get("series-product-name"),
    row.get("item-position-in-series"),
    50,
    row.get("series-ASIN"),
)
```

Later, `CanonicalizationService._convert_metadata` constructs a structured value:

```python
Series(
    title=metadata.series_title,
    asin=metadata.series_asin,
    position=metadata.series_position,
)
```

A source parser could construct a series structure directly from the three columns, but that would be a proposed reorganization rather than an existing source-parser requirement.
The same file's `is_default_personal_document` combines `DocumentProvider` and `Filename` into one Boolean classification, which can remain domain logic.

This qualifies A9's recommendation: the current application demonstrates multi-field construction, but not a need for a dedicated combining operator in the parser framework.
Ordinary Python constructor calls may suffice.
