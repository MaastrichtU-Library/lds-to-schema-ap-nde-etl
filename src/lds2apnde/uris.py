"""ARK-based subject URIs (design D10) and authority URI canonicalisation (design D6)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from rdflib import Literal, URIRef
from rdflib.namespace import RDF

from . import report as r
from .config import Config
from .load import SourceGraph
from .namespaces import DCTERMS, O
from .report import Report
from .select import SelectedItem, omeka_id

ARK_PATTERN = re.compile(r"^ark:/")

_WIKIDATA = re.compile(r"^https?://(?:www\.)?wikidata\.org/(?:wiki|entity)/(Q[0-9]+)/?$")
_CREATIVE_COMMONS = re.compile(r"^https?://creativecommons\.org/((?:licenses|publicdomain)/[^?#]*)")
_GEONAMES = re.compile(r"^https?://(?:sws\.|www\.)?geonames\.org/([0-9]+)(?:/[^?#]*)?/?$")


def canonicalise(uri: URIRef) -> URIRef:
    """Rewrite an authority URI to the form used by the NDE Network of Terms (D6).

    Wikidata -> http://www.wikidata.org/entity/Qn; Creative Commons -> http://creativecommons.org/…/
    without deed/legalcode suffixes; GeoNames -> http://www.geonames.org/{id}. Everything else,
    including LoC, VIAF and STCN, is returned unchanged.
    """
    value = str(uri)
    if match := _WIKIDATA.match(value):
        return URIRef(f"http://www.wikidata.org/entity/{match.group(1)}")
    if match := _CREATIVE_COMMONS.match(value):
        segments = [s for s in match.group(1).split("/") if s]
        while segments and segments[-1].startswith(("deed", "legalcode")):
            segments.pop()
        return URIRef("http://creativecommons.org/" + "/".join(segments) + "/")
    if match := _GEONAMES.match(value):
        return URIRef(f"http://www.geonames.org/{match.group(1)}")
    return uri


def ark_of(source: SourceGraph, item: URIRef) -> str | None:
    """The first dc:identifier, in document order, that starts with `ark:/`."""
    for value in source.values(item, DCTERMS.identifier):
        if isinstance(value, Literal) and ARK_PATTERN.match(str(value)):
            return str(value).strip()
    return None


@dataclass(frozen=True)
class Record:
    """A selected item that will be converted."""

    item: SelectedItem
    ark: str
    subject: URIRef


class UriRewriter:
    """Maps Omeka item URIs to their n2t URIs and canonicalises authority URIs."""

    def __init__(self, uri_map: dict[URIRef, URIRef]):
        self.uri_map = uri_map

    def __call__(self, uri: URIRef) -> URIRef:
        if uri in self.uri_map:
            return self.uri_map[uri]
        return canonicalise(uri)


def build_records(
    source: SourceGraph, config: Config, selected: list[SelectedItem], report: Report
) -> tuple[list[Record], UriRewriter]:
    """Give every selected item its n2t subject URI; skip and report items without an ARK.

    The URI map covers every Omeka item in the dump that has an ARK (a superset of the selected
    items), so an item URI used as a value anywhere in the output is never published as an API URI.
    """
    uri_map: dict[URIRef, URIRef] = {}
    for item in source.subjects(RDF.type, O.Item):
        if isinstance(item, URIRef) and (ark := ark_of(source, item)):
            uri_map[item] = URIRef(config.ark_resolver + ark)

    records = []
    for item in selected:
        ark = ark_of(source, item.uri)
        if ark is None:
            identifiers = ", ".join(str(v) for v in source.values(item.uri, DCTERMS.identifier)) or "none"
            report.add(item.uri, item.omeka_id, r.SKIPPED_NO_ARK, f"dc:identifier values: {identifiers}")
            continue
        records.append(Record(item, ark, uri_map[item.uri]))
    return records, UriRewriter(uri_map)


__all__ = ["canonicalise", "ark_of", "build_records", "Record", "UriRewriter", "omeka_id"]
