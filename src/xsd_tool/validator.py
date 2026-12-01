from __future__ import annotations

from dataclasses import dataclass, field

from lxml import etree

from .xmlparse import parse_xml, secure_parser


@dataclass
class ValidationIssue:
    line: int
    column: int
    message: str


@dataclass
class ValidationReport:
    valid: bool
    issues: list[ValidationIssue] = field(default_factory=list)


class SchemaError(ValueError):
    """The XSD itself is malformed or not a valid schema."""


def load_schema(xsd: bytes | str) -> etree.XMLSchema:
    data = xsd.encode() if isinstance(xsd, str) else xsd
    try:
        return etree.XMLSchema(etree.fromstring(data, secure_parser()))
    except (etree.XMLSyntaxError, etree.XMLSchemaParseError) as exc:
        raise SchemaError(str(exc)) from exc


def validate(xml: bytes | str, xsd: bytes | str) -> ValidationReport:
    """Validate a document. Syntax errors in the XML are reported as issues."""
    schema = load_schema(xsd)
    try:
        document = parse_xml(xml)
    except etree.XMLSyntaxError as exc:
        line, column = exc.position
        return ValidationReport(
            False, [ValidationIssue(line, column, f"Not well-formed: {exc.msg}")]
        )
    if schema.validate(document):
        return ValidationReport(True)
    return ValidationReport(
        False,
        [ValidationIssue(e.line, e.column, e.message) for e in schema.error_log],
    )
