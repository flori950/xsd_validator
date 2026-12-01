from pathlib import Path

import pytest
from lxml import etree

from xsd_tool import generate_xsd, validate
from xsd_tool.inference import infer_type

FIXTURES = Path(__file__).parent / "fixtures"
XS = "{http://www.w3.org/2001/XMLSchema}"


def load(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


@pytest.mark.parametrize("name", ["catalog.xml", "feed.xml", "ecb.xml", "unqualified.xml"])
@pytest.mark.parametrize("strict", [False, True])
def test_generated_schema_accepts_its_source(name, strict):
    xml = load(name)
    report = validate(xml, generate_xsd(xml, strict=strict))
    assert report.valid, report.issues


def test_namespace_becomes_target_namespace():
    schema = etree.fromstring(generate_xsd(load("catalog.xml")).encode())
    assert schema.get("targetNamespace") == "urn:example:catalog"
    assert schema.get("elementFormDefault") == "qualified"


def test_same_name_in_different_places_keeps_both_definitions():
    # <title> under <book> and under <publisher>: the old generator skipped the
    # second one, so the schema rejected its own source.
    schema = etree.fromstring(generate_xsd(load("catalog.xml")).encode())
    titles = schema.findall(f".//{XS}element[@name='title']")
    assert len(titles) == 2


def test_occurrence_and_optionality():
    schema = etree.fromstring(generate_xsd(load("catalog.xml")).encode())
    author = schema.find(f".//{XS}element[@name='author']")
    note = schema.find(f".//{XS}element[@name='note']")
    book = schema.find(f".//{XS}element[@name='book']")
    assert author.get("maxOccurs") == "unbounded"
    assert note.get("minOccurs") == "0"
    assert book.get("maxOccurs") == "unbounded"
    assert book.get("minOccurs") is None  # required once, not twice


def test_types_are_inferred_from_all_values():
    schema = etree.fromstring(generate_xsd(load("catalog.xml"), strict=True).encode())
    by_name = {e.get("name"): e for e in schema.iter(f"{XS}element")}
    # price holds "54.90" and "32": decimal, not integer.
    price_ext = by_name["price"].find(f".//{XS}extension")
    assert price_ext.get("base") == "xs:decimal"
    assert by_name["published"].get("type") == "xs:date"
    attrs = {a.get("name"): a for a in schema.iter(f"{XS}attribute")}
    assert attrs["available"].get("type") == "xs:boolean"
    assert attrs["updated"].get("type") == "xs:dateTime"
    assert attrs["id"].get("use") == "required"


def test_interleaved_children_use_a_choice():
    schema = etree.fromstring(generate_xsd(load("feed.xml")).encode())
    feed = schema.find(f"{XS}element[@name='feed']")
    assert feed.find(f"{XS}complexType/{XS}choice") is not None


def test_mixed_content():
    schema = etree.fromstring(generate_xsd(load("feed.xml")).encode())
    p = schema.find(f".//{XS}element[@name='p']/{XS}complexType")
    assert p.get("mixed") == "true"


def test_combining_samples_widens_the_schema():
    first = b"<r><a>1</a></r>"
    second = b"<r><a>x</a><b/></r>"
    xsd = generate_xsd(first, second, strict=True)
    assert validate(first, xsd).valid and validate(second, xsd).valid
    with pytest.raises(ValueError):
        generate_xsd(b"<r/>", b"<other/>")


def test_schema_rejects_a_different_document():
    xsd = generate_xsd(b"<r><a>1</a></r>", strict=True)
    report = validate(b"<r><a>not a number</a></r>", xsd)
    assert not report.valid
    assert report.issues[0].line == 1


def test_malformed_xml_is_reported_with_position():
    report = validate(b"<r>\n<a></r>", generate_xsd(b"<r/>"))
    assert not report.valid
    assert report.issues[0].line == 2


def test_external_entities_are_not_resolved(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP SECRET")
    xxe = f'<!DOCTYPE r [<!ENTITY x SYSTEM "file://{secret}">]><r>&x;</r>'.encode()
    assert b"TOP SECRET" not in generate_xsd(xxe).encode()


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (["1", "22", "-3"], "xs:integer"),
        (["1", "2.5"], "xs:decimal"),
        (["true", "false"], "xs:boolean"),
        (["2026-12-01"], "xs:date"),
        (["2026-12-01T10:00:00+01:00"], "xs:dateTime"),
        (["https://example.com/a"], "xs:anyURI"),
        (["1", "abc"], "xs:string"),
        ([" ", ""], "xs:string"),
    ],
)
def test_infer_type(values, expected):
    assert infer_type(values) == expected


def test_foreign_namespace_content_uses_a_wildcard():
    schema = etree.fromstring(generate_xsd(load("ecb.xml")).encode())
    assert schema.get("targetNamespace") == "http://www.gesmes.org/xml/2002-08-01"
    wildcard = schema.find(f".//{XS}any")
    assert wildcard.get("namespace") == "http://www.ecb.int/vocabulary/2002-08-01/eurofxref"
    assert wildcard.get("processContents") == "lax"
