"""Per-field value shapers: language tagging, duplicates, term nodes, identifiers, dates.

Design D2, D3, D4, D5, D11 and the conversion spec. Every shaper adds triples for one record and
one configured field to the output graph, and reports what it drops or falls back on.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import RDF, XSD
from rdflib.term import Node

from . import report as r
from .config import Config, FieldMapping
from .load import SourceGraph
from .namespaces import EDTF, O, SDO
from .report import Report
from .uris import Record, UriRewriter

JOIN_SEPARATOR = " ; "
UNDETERMINED = "und"

_YEAR = re.compile(r"^-?[0-9]{4}$")
_YEAR_MONTH = re.compile(r"^-?[0-9]{4}-(0[1-9]|1[0-2])$")
_DATE = re.compile(r"^-?[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$")
# EDTF dates and intervals as accepted by the SCHEMA-AP-NDE v1.11 shapes.
_EDTF = re.compile(
    r"^(-?[0-9]{4}-2[1-4]|-?[0-9]{4}-((0[1-9]|1[0-2])-XX|XX(-XX)?)|-?[0-9]{2}([0-9]X|XX)|Y-?[1-9][0-9]{4,}"
    r"|-?[0-9]{4}(-(0[1-9]|1[0-2])(-(0[1-9]|[12][0-9]|3[01]))?)?[?~%]?"
    r"(/(-?[0-9]{4}(-(0[1-9]|1[0-2])(-(0[1-9]|[12][0-9]|3[01]))?)?[?~%]?|\.\.)?)?"
    r"|(\.\.)?/-?[0-9]{4}(-(0[1-9]|1[0-2])(-(0[1-9]|[12][0-9]|3[01]))?)?[?~%]?)$"
)
_KEPT_DATE_TYPES = (XSD.gYear, XSD.gYearMonth, XSD.date)
_PLAIN_TYPES = (None, XSD.string)


def node_id(*parts: object) -> BNode:
    """A deterministic blank node: identical across runs on the same input and config."""
    digest = hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()
    return BNode("n" + digest[:24])


def interpret_date(value: Node) -> Literal | None:
    """Type a source date for schema:dateCreated, or return None if it cannot be interpreted."""
    if not isinstance(value, Literal):
        return None
    text = str(value).strip()
    if value.datatype in _KEPT_DATE_TYPES or value.datatype == EDTF.EDTF:
        return Literal(text, datatype=value.datatype)
    if value.datatype not in _PLAIN_TYPES:
        return None
    if _YEAR.match(text):
        return Literal(text, datatype=XSD.gYear)
    if _YEAR_MONTH.match(text):
        return Literal(text, datatype=XSD.gYearMonth)
    if _DATE.match(text):
        return Literal(text, datatype=XSD.date)
    if _EDTF.match(text):
        return Literal(text, datatype=EDTF.EDTF)
    return None


class Shaper:
    """Shapes the values of one record into the output graph."""

    def __init__(
        self, source: SourceGraph, config: Config, report: Report, rewrite: UriRewriter, out: Graph
    ) -> None:
        self.source = source
        self.config = config
        self.report = report
        self.rewrite = rewrite
        self.out = out

    # -- helpers -----------------------------------------------------------------------------

    def tag(self, value: Literal) -> Literal:
        """Rule D2: keep the source language tag, otherwise use the default language."""
        return Literal(str(value), lang=value.language or self.config.default_language)

    def _report(self, record: Record, rule: str, detail: str) -> None:
        self.report.add(record.subject, record.item.omeka_id, rule, detail)

    def _curie(self, uri: URIRef) -> str:
        return self.out.namespace_manager.normalizeUri(uri)

    def labels(self, uri: URIRef) -> list[Literal]:
        """The o:label values of a URI in document order, falling back to its canonical form."""
        labels = [v for v in self.source.values(uri, O.label) if isinstance(v, Literal)]
        if not labels:
            canonical = self.rewrite(uri)
            if canonical != uri:
                labels = [v for v in self.source.values(canonical, O.label) if isinstance(v, Literal)]
        return labels

    def first_per_language(
        self, record: Record, values: Iterable[Literal], rule: str, context: str
    ) -> list[Literal]:
        """Rule D3: keep the first value per language, report the others."""
        kept: dict[str, Literal] = {}
        for value in values:
            tagged = self.tag(value)
            if tagged.language in kept:
                if tagged != kept[tagged.language]:
                    self._report(record, rule, f"{context}: kept {kept[tagged.language]!s} dropped {tagged!s}")
                continue
            kept[tagged.language] = tagged
        return list(kept.values())

    def literal_values(self, record: Record, mapping: FieldMapping) -> list[Literal]:
        """The field's values as literals, in document order.

        A URI value in a literal field (the Book template allows this, e.g. for shortDescription)
        is replaced by its first label; without a label it is dropped and reported.
        """
        result = []
        for value in self.source.values(record.item.uri, mapping.source):
            if isinstance(value, Literal):
                result.append(value)
            elif isinstance(value, URIRef):
                labels = self.labels(value)
                if labels:
                    result.append(labels[0])
                else:
                    self._report(
                        record, r.DROPPED_UNLABELLED_URI_VALUE, f"{self._curie(mapping.source)}: <{value}>"
                    )
        return result

    # -- shapes ------------------------------------------------------------------------------

    def apply(self, record: Record, mapping: FieldMapping) -> None:
        getattr(self, f"shape_{mapping.shape}")(record, mapping)

    def shape_lang_literal(self, record: Record, mapping: FieldMapping) -> None:
        for value in self.literal_values(record, mapping):
            self.out.add((record.subject, mapping.target, self.tag(value)))

    def shape_first_lang_literal(self, record: Record, mapping: FieldMapping) -> None:
        values = self.literal_values(record, mapping)
        context = self._curie(mapping.source)
        for value in self.first_per_language(record, values, r.DROPPED_DUPLICATE_VALUE, context):
            self.out.add((record.subject, mapping.target, value))

    def shape_joined_lang_literal(self, record: Record, mapping: FieldMapping) -> None:
        by_language: dict[str, list[str]] = {}
        for value in self.literal_values(record, mapping):
            tagged = self.tag(value)
            by_language.setdefault(tagged.language, []).append(str(tagged))
        for language, parts in by_language.items():
            self.out.add((record.subject, mapping.target, Literal(JOIN_SEPARATOR.join(parts), lang=language)))

    def _term_node(self, record: Record, mapping: FieldMapping, value: Node, types: tuple[URIRef, ...]) -> None:
        if isinstance(value, URIRef):
            canonical = self.rewrite(value)
            node = node_id(record.subject, mapping.target, canonical)
            labels = self.labels(value)
            if labels:
                names = self.first_per_language(record, labels, r.DROPPED_DUPLICATE_TERM_LABEL, f"<{canonical}>")
            else:
                names = [Literal(str(canonical), lang=UNDETERMINED)]
                self._report(record, r.FALLBACK_UNLABELLED_TERM, f"{self._curie(mapping.source)}: <{canonical}>")
            self.out.add((node, SDO.sameAs, canonical))
        elif isinstance(value, Literal):
            node = node_id(record.subject, mapping.target, value.n3())
            names = [self.tag(value)]
        else:
            return
        self.out.add((record.subject, mapping.target, node))
        for rdf_type in types:
            self.out.add((node, RDF.type, rdf_type))
        for name in names:
            self.out.add((node, SDO.name, name))

    def shape_agent(self, record: Record, mapping: FieldMapping) -> None:
        types = (mapping.agent_type,) if mapping.agent_type else ()
        for value in self.source.values(record.item.uri, mapping.source):
            self._term_node(record, mapping, value, types)

    def shape_place(self, record: Record, mapping: FieldMapping) -> None:
        for value in self.source.values(record.item.uri, mapping.source):
            self._term_node(record, mapping, value, (SDO.Place,))

    def shape_defined_term(self, record: Record, mapping: FieldMapping) -> None:
        for value in self.source.values(record.item.uri, mapping.source):
            self._term_node(record, mapping, value, (SDO.DefinedTerm,))

    def shape_property_value(self, record: Record, mapping: FieldMapping) -> None:
        """Literal values become PropertyValue identifiers; URI values are dropped (D11)."""
        for value in self.source.values(record.item.uri, mapping.source):
            if not isinstance(value, Literal):
                continue
            node = node_id(record.subject, mapping.target, mapping.property_id, str(value))
            self.out.add((record.subject, mapping.target, node))
            self.out.add((node, RDF.type, SDO.PropertyValue))
            self.out.add((node, SDO.propertyID, Literal(mapping.property_id)))
            self.out.add((node, SDO.value, Literal(str(value))))

    def shape_date(self, record: Record, mapping: FieldMapping) -> None:
        """At most one date; typed per the conversion spec; others reported."""
        kept: Literal | None = None
        context = self._curie(mapping.source)
        for value in self.source.values(record.item.uri, mapping.source):
            interpreted = interpret_date(value)
            if interpreted is None:
                self._report(record, r.DROPPED_UNINTERPRETABLE_DATE, f"{context}: {value}")
            elif kept is None:
                kept = interpreted
            else:
                self._report(record, r.DROPPED_EXTRA_DATE, f"{context}: kept {kept!s} dropped {interpreted!s}")
        if kept is not None:
            self.out.add((record.subject, mapping.target, kept))

    # -- built-in fields ---------------------------------------------------------------------

    def ark_identifier(self, record: Record) -> None:
        self.out.add((record.subject, SDO.identifier, Literal(record.ark)))

    def sd_date_published(self, record: Record) -> None:
        """sdDatePublished from o:modified; o:created when the item was never modified."""
        modified = self.source.value(record.item.uri, O.modified)
        if modified is None:
            modified = self.source.value(record.item.uri, O.created)
            if modified is None:
                self._report(record, r.MISSING_SD_DATE, "the record gets no sdDatePublished")
                return
            self._report(record, r.FALLBACK_SD_DATE_FROM_CREATED, str(modified))
        self.out.add((record.subject, SDO.sdDatePublished, Literal(str(modified), datatype=XSD.dateTime)))
