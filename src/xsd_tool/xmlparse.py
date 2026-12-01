"""Hardened XML parsing shared by generator and validator."""

from __future__ import annotations

from lxml import etree


def secure_parser() -> etree.XMLParser:
    # No entity expansion, no DTD loading, no network: blocks XXE and
    # "billion laughs" style input. Comments and processing instructions are
    # irrelevant for schema work and are dropped.
    return etree.XMLParser(
        resolve_entities=False,
        load_dtd=False,
        no_network=True,
        huge_tree=False,
        remove_comments=True,
        remove_pis=True,
    )


def parse_xml(data: bytes | str) -> etree._ElementTree:
    if isinstance(data, str):
        data = data.encode()
    return etree.ElementTree(etree.fromstring(data, secure_parser()))
