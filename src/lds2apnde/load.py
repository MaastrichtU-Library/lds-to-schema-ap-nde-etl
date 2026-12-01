"""Input loading with a document-order index (design D3b, D14).

rdflib graphs are unordered sets. Rules such as "first name" and the `size` join
depend on the order in which the values appear in the dump, so the store used for
parsing records the order in which the parser adds each triple.
"""

from __future__ import annotations

import gzip
from collections.abc import Iterator
from pathlib import Path

from rdflib import Dataset, Literal, URIRef
from rdflib.plugins.stores.memory import Memory
from rdflib.term import Node

# File extension -> rdflib parser name.
EXTENSION_FORMATS: dict[str, str] = {
    ".ttl": "turtle",
    ".turtle": "turtle",
    ".nt": "nt",
    ".ntriples": "nt",
    ".nq": "nquads",
    ".nquads": "nquads",
    ".jsonld": "json-ld",
    ".json": "json-ld",
    ".rdf": "xml",
    ".xml": "xml",
    ".owl": "xml",
    ".n3": "n3",
    ".trig": "trig",
}

# Names accepted by --input-format -> rdflib parser name.
INPUT_FORMAT_ALIASES: dict[str, str] = {
    "turtle": "turtle",
    "ttl": "turtle",
    "ntriples": "nt",
    "nt": "nt",
    "nquads": "nquads",
    "nq": "nquads",
    "jsonld": "json-ld",
    "json-ld": "json-ld",
    "rdfxml": "xml",
    "xml": "xml",
    "n3": "n3",
    "trig": "trig",
}

COMPRESSION_EXTENSIONS = (".gz",)


class InputError(Exception):
    """The input file cannot be found or its format cannot be determined."""


class OrderedMemory(Memory):
    """A Memory store that remembers the order in which triples were first added."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order: dict[tuple[Node, Node, Node], int] = {}

    def add(self, triple, context, quoted=False):  # noqa: D401 - rdflib signature
        if triple not in self.order:
            self.order[triple] = len(self.order)
        super().add(triple, context, quoted)


class SourceGraph:
    """The parsed input: a union graph plus the document order of its triples."""

    def __init__(self, dataset: Dataset, order: dict[tuple[Node, Node, Node], int]):
        self.graph = dataset
        self._order = order

    def __len__(self) -> int:
        return len(self._order)

    def position(self, s: Node, p: Node, o: Node) -> int:
        return self._order.get((s, p, o), len(self._order))

    def values(self, subject: Node, predicate: URIRef) -> list[Node]:
        """All objects of (subject, predicate), in document order."""
        objects = set(self.graph.objects(subject, predicate))
        return sorted(objects, key=lambda o: self.position(subject, predicate, o))

    def value(self, subject: Node, predicate: URIRef) -> Node | None:
        """The first object of (subject, predicate) in document order, or None."""
        values = self.values(subject, predicate)
        return values[0] if values else None

    def subjects(self, predicate: URIRef, obj: Node) -> list[Node]:
        subjects = set(self.graph.subjects(predicate, obj))
        return sorted(subjects, key=lambda s: self.position(s, predicate, obj))

    def triples_in_order(self) -> Iterator[tuple[Node, Node, Node]]:
        return iter(sorted(self._order, key=self._order.__getitem__))

    def literal_str(self, subject: Node, predicate: URIRef) -> str | None:
        value = self.value(subject, predicate)
        return str(value) if isinstance(value, (Literal, URIRef)) else None


def strip_extensions(path: Path) -> tuple[str, str | None]:
    """Return the stem of a dump file without compression and RDF extensions, plus the RDF extension."""
    name = path.name
    lower = name.lower()
    for ext in COMPRESSION_EXTENSIONS:
        if lower.endswith(ext):
            name = name[: -len(ext)]
            lower = lower[: -len(ext)]
    for ext in sorted(EXTENSION_FORMATS, key=len, reverse=True):
        if lower.endswith(ext):
            return name[: -len(ext)], ext
    return name, None


def detect_format(path: Path, input_format: str | None = None) -> str:
    """Determine the rdflib parser name for the input file."""
    if input_format:
        key = input_format.lower()
        if key not in INPUT_FORMAT_ALIASES:
            raise InputError(
                f"Unknown --input-format '{input_format}'. "
                f"Use one of: {', '.join(sorted(INPUT_FORMAT_ALIASES))}"
            )
        return INPUT_FORMAT_ALIASES[key]
    _, ext = strip_extensions(path)
    if ext is None:
        raise InputError(
            f"Cannot determine the RDF format of '{path}' from its extension. "
            "Pass --input-format (for example --input-format turtle)."
        )
    return EXTENSION_FORMATS[ext]


def load(path: Path, input_format: str | None = None) -> SourceGraph:
    """Parse the dump into an order-aware source graph. `.gz` input is decompressed transparently."""
    if not path.is_file():
        raise InputError(f"Input file not found: {path}")
    fmt = detect_format(path, input_format)
    store = OrderedMemory()
    dataset = Dataset(store=store, default_union=True)
    opener = gzip.open if path.name.lower().endswith(".gz") else open
    with opener(path, "rb") as fh:
        dataset.parse(source=fh, format=fmt, publicID=path.resolve().as_uri())
    return SourceGraph(dataset, store.order)
