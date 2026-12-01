"""Item selection by resource-template label (design D12)."""

from __future__ import annotations

from dataclasses import dataclass

from rdflib import Literal, URIRef
from rdflib.namespace import RDF

from .config import Config, TemplateMapping
from .load import SourceGraph
from .namespaces import O


@dataclass(frozen=True)
class SelectedItem:
    uri: URIRef
    omeka_id: str
    template: TemplateMapping


def _sort_key(item: SelectedItem) -> tuple[int, str]:
    try:
        return int(item.omeka_id), str(item.uri)
    except ValueError:
        return 0, str(item.uri)


def omeka_id(source: SourceGraph, uri: URIRef) -> str:
    value = source.value(uri, O.id)
    return str(value) if isinstance(value, Literal) else ""


def select_items(source: SourceGraph, config: Config) -> list[SelectedItem]:
    """Omeka items whose resource template's o:label is a configured template, ordered by Omeka id."""
    selected = []
    for uri in source.subjects(RDF.type, O.Item):
        if not isinstance(uri, URIRef):
            continue
        template_uri = source.value(uri, O.resource_template)
        if template_uri is None:
            continue
        label = source.value(template_uri, O.label)
        if label is None or str(label) not in config.templates:
            continue
        selected.append(SelectedItem(uri, omeka_id(source, uri), config.templates[str(label)]))
    return sorted(selected, key=_sort_key)
