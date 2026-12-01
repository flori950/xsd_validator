# XSD Creator and Validator

Generates an XML Schema (XSD 1.0) from sample XML, validates XML against a schema, and downloads XML feeds listed in a CSV. Works from the command line or in the browser.

## What the generator does

It reads the whole document and merges every occurrence of an element before writing the schema:

- **Repeated elements** get `maxOccurs="unbounded"`; elements or attributes missing in some occurrences become optional, the others required.
- **Same name, different place** (for example `<title>` in `<book>` and in `<publisher>`) keeps a separate definition for each place.
- **Interleaved children** (`a, b, a`) become an unbounded `xs:choice`, so the schema still accepts the sample.
- **Mixed content** (`<p>text <b>bold</b> text</p>`) is declared as `mixed`.
- **Namespaces:** the root's namespace becomes `targetNamespace` with qualified elements. Content from other namespaces (for example the `eurofxref` cubes inside the ECB's `gesmes` envelope) is accepted through an `xs:any` wildcard; unqualified children get `form="unqualified"`.
- **Typed values** (`--strict`): the narrowest type that fits *every* value: `xs:boolean`, `xs:integer`, `xs:decimal`, `xs:date`, `xs:dateTime`, `xs:anyURI`, otherwise `xs:string`.
- **Several samples** can be combined into one schema that accepts all of them.

Parsing is hardened: no entity expansion, no DTD loading, no network access (no XXE).

## Install

```bash
python -m venv .venv
.venv/bin/pip install -e ".[web]"     # CLI + web interface (CLI alone: pip install -e .)
```

Python 3.12 or newer.

## Command line

```bash
xsd-tool create feed.xml                     # → xsd_files/feed.xsd
xsd-tool create xml_files/ --strict          # one schema per file, typed values
xsd-tool create xml_files/ --combine orders  # one schema for all files → xsd_files/orders.xsd

xsd-tool validate feed.xml                   # against xsd_files/feed.xsd
xsd-tool validate xml_files/ --schema orders.xsd

xsd-tool download examples/urls.csv          # CSV with header name,url → xml_files/<name>.xml
```

Exit codes: `0` everything valid or created, `1` at least one file invalid or failed, `2` the schema itself is broken. Validation errors are printed with line and column.

## Web interface

```bash
xsd-tool serve        # http://127.0.0.1:8010
```

Two views: **Generate schema** (paste or drop XML, copy or download the XSD, hand it to the validator) and **Validate** (XML and XSD side by side, problems with line and column; click a position to jump to it). Files are processed in memory and never stored. The JSON API is documented at `/api/docs` (`POST /api/generate`, `POST /api/validate`).

## Python

```python
from xsd_tool import generate_xsd, validate

xsd = generate_xsd(open("feed.xml", "rb").read(), strict=True)
report = validate(open("other.xml", "rb").read(), xsd)
for issue in report.issues:
    print(issue.line, issue.message)
```

## Development

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
.venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests
```

## License

MIT
