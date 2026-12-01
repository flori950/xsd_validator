"""Build an XSD from one or more sample documents.

The generator walks the whole document and merges every occurrence of an
element at the same position (path) before writing the schema, so

* repeated elements get maxOccurs="unbounded",
* children or attributes missing in some occurrences become optional,
* types are inferred from all values, not only the first one,
* interleaved children (a, b, a) become an unbounded choice instead of a
  sequence that would reject the source document,
* a default namespace on the root becomes the targetNamespace.

Local (nested) element declarations are used, so elements with the same name
in different places can have different content.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from lxml import etree

from .inference import infer_type
from .xmlparse import parse_xml

XS = "http://www.w3.org/2001/XMLSchema"
_X = f"{{{XS}}}"


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def _namespace(tag: str) -> str | None:
    return tag[1:].split("}", 1)[0] if tag.startswith("{") else None


@dataclass
class _Node:
    tag: str  # Clark notation: {namespace}local or just local
    instances: int = 0
    texts: list[str] = field(default_factory=list)
    mixed: bool = False
    attributes: dict[str, list[str]] = field(default_factory=dict)
    children: dict[str, _Node] = field(default_factory=dict)
    # Per parent instance: how many times each child appears.
    child_counts: list[Counter[str]] = field(default_factory=list)
    child_orders: list[list[str]] = field(default_factory=list)

    @property
    def name(self) -> str:
        return _local(self.tag)

    @property
    def namespace(self) -> str | None:
        return _namespace(self.tag)

    def observe(self, element: etree._Element) -> None:
        self.instances += 1
        for key, value in element.attrib.items():
            self.attributes.setdefault(key, []).append(value)
        kids = [c for c in element if isinstance(c.tag, str)]
        text = (element.text or "") + "".join(c.tail or "" for c in kids)
        if kids and text.strip():
            self.mixed = True
        elif not kids and text.strip():
            self.texts.append(text)
        # Children are keyed by namespace and name: <Cube> in two namespaces
        # are different elements.
        order = [c.tag for c in kids]
        self.child_orders.append(order)
        self.child_counts.append(Counter(order))
        for child in kids:
            self.children.setdefault(child.tag, _Node(child.tag)).observe(child)

    def child_names(self) -> list[str]:
        """Children in first-seen order across all instances."""
        seen: list[str] = []
        for order in self.child_orders:
            for name in order:
                if name not in seen:
                    seen.append(name)
        return seen

    def is_sequence(self) -> bool:
        """True if every instance lists children in one consistent block order."""
        rank = {name: i for i, name in enumerate(self.child_names())}
        for order in self.child_orders:
            blocks = [n for i, n in enumerate(order) if i == 0 or order[i - 1] != n]
            if len(blocks) != len(set(blocks)):
                return False
            if [rank[b] for b in blocks] != sorted(rank[b] for b in blocks):
                return False
        return True


def _occurs(parent: _Node, name: str) -> tuple[int, int]:
    counts = [c.get(name, 0) for c in parent.child_counts]
    # A repeated element is required once, not as often as in the sample:
    # two <book>s in the sample must not make two the minimum.
    return min(min(counts), 1), max(counts)


def _is_foreign(node: _Node, target: str | None) -> bool:
    return node.namespace is not None and node.namespace != target


def _write(
    node: _Node,
    parent_xsd: etree._Element,
    strict: bool,
    occurs: tuple[int, int] | None,
    target: str | None,
) -> None:
    if _is_foreign(node, target):
        # Content from another namespace (for example the eurofxref <Cube>
        # inside a gesmes envelope) cannot be declared in this schema
        # document. A wildcard accepts it and validates it when a schema for
        # that namespace is available.
        wildcard = etree.SubElement(
            parent_xsd, f"{_X}any", namespace=node.namespace or "", processContents="lax"
        )
        if occurs is not None:
            low, high = occurs
            if low != 1:
                wildcard.set("minOccurs", str(low))
            if high > 1:
                wildcard.set("maxOccurs", "unbounded")
        return

    decl = etree.SubElement(parent_xsd, f"{_X}element", name=node.name)
    if target and node.namespace is None:
        # An unqualified child inside a namespaced document.
        decl.set("form", "unqualified")
    if occurs is not None:
        low, high = occurs
        if low != 1:
            decl.set("minOccurs", str(low))
        if high > 1:
            decl.set("maxOccurs", "unbounded")

    simple_type = infer_type(node.texts) if strict else "xs:string"

    if not node.children and not node.attributes:
        if node.texts or node.mixed:
            decl.set("type", simple_type)
        else:
            # Always empty in the samples: allow text, since empty is valid xs:string.
            decl.set("type", "xs:string")
        return

    complex_type = etree.SubElement(decl, f"{_X}complexType")

    if not node.children:
        content = etree.SubElement(complex_type, f"{_X}simpleContent")
        holder = etree.SubElement(content, f"{_X}extension", base=simple_type)
    else:
        if node.mixed:
            complex_type.set("mixed", "true")
        if node.is_sequence():
            group = etree.SubElement(complex_type, f"{_X}sequence")
            foreign_done: set[str] = set()
            for name in node.child_names():
                child = node.children[name]
                if _is_foreign(child, target):
                    # One wildcard per foreign namespace; several would make
                    # the content model ambiguous (Unique Particle Attribution).
                    if child.namespace in foreign_done:
                        continue
                    foreign_done.add(child.namespace or "")
                    siblings = [c for c in node.children.values() if c.namespace == child.namespace]
                    _write(
                        child,
                        group,
                        strict,
                        (
                            0 if len(siblings) > 1 else _occurs(node, name)[0],
                            2 if len(siblings) > 1 else _occurs(node, name)[1],
                        ),
                        target,
                    )
                    continue
                _write(child, group, strict, _occurs(node, name), target)
        else:
            group = etree.SubElement(
                complex_type, f"{_X}choice", minOccurs="0", maxOccurs="unbounded"
            )
            foreign_done = set()
            for name in node.child_names():
                child = node.children[name]
                if _is_foreign(child, target):
                    if child.namespace in foreign_done:
                        continue
                    foreign_done.add(child.namespace or "")
                _write(child, group, strict, None, target)
        holder = complex_type

    for attr, values in sorted(node.attributes.items()):
        if attr.startswith("{"):
            # xml:lang, xsi:* and other foreign-namespace attributes are not
            # declared; xsi is handled by the validator itself.
            continue
        definition = etree.SubElement(
            holder,
            f"{_X}attribute",
            name=attr,
            type=infer_type(values) if strict else "xs:string",
        )
        if len(values) == node.instances:
            definition.set("use", "required")


def generate_xsd(*documents: bytes | str, strict: bool = False) -> str:
    """Return an XSD (as text) that accepts every given sample document.

    `strict=True` infers types such as xs:integer, xs:date or xs:boolean;
    otherwise every value is xs:string.
    """
    if not documents:
        raise ValueError("at least one XML document is required")

    roots = [parse_xml(doc).getroot() for doc in documents]
    names = {_local(r.tag) for r in roots}
    namespaces = {_namespace(r.tag) for r in roots}
    if len(names) != 1 or len(namespaces) != 1:
        raise ValueError("all samples must share the same root element and namespace")

    root = _Node(roots[0].tag)
    for element in roots:
        root.observe(element)

    namespace = namespaces.pop()
    nsmap = {"xs": XS}
    schema = etree.Element(f"{_X}schema", nsmap=nsmap)
    if namespace:
        schema.set("targetNamespace", namespace)
        schema.set("elementFormDefault", "qualified")
        schema = _with_default_ns(schema, namespace)
    _write(root, schema, strict, None, namespace)
    return etree.tostring(
        schema, pretty_print=True, xml_declaration=True, encoding="UTF-8"
    ).decode()


def _with_default_ns(schema: etree._Element, namespace: str) -> etree._Element:
    # lxml cannot change nsmap after creation; rebuild with the target namespace
    # declared as default so references in the schema resolve.
    rebuilt = etree.Element(schema.tag, nsmap={"xs": XS, None: namespace})
    for key, value in schema.attrib.items():
        rebuilt.set(key, value)
    return rebuilt
