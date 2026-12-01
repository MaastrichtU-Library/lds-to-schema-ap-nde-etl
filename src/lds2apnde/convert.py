"""Record assembly: turn the selected items of a source graph into SCHEMA-AP-NDE records (D1, D7, D11)."""

from __future__ import annotations

from rdflib import Graph
from rdflib.namespace import RDF

from .config import Config
from .load import SourceGraph
from .media import MediaBuilder
from .namespaces import SDO
from .report import Report
from .select import select_items
from .shapers import Shaper
from .uris import build_records


def convert(source: SourceGraph, config: Config, report: Report) -> Graph:
    """Build the output graph. Only the configured mapping is emitted (profile-only)."""
    out = Graph()
    out.bind("schema", SDO)

    selected = select_items(source, config)
    report.items_selected = len(selected)
    records, rewrite = build_records(source, config, selected, report)

    shaper = Shaper(source, config, report, rewrite, out)
    media = MediaBuilder(source, config, report, out)

    out.add((config.dataset_uri, RDF.type, SDO.Dataset))
    for record in records:
        report.record_ids[record.subject] = record.item.omeka_id
        for rdf_type in record.item.template.types:
            out.add((record.subject, RDF.type, rdf_type))
        shaper.ark_identifier(record)
        for mapping in record.item.template.fields:
            shaper.apply(record, mapping)
        shaper.sd_date_published(record)
        out.add((record.subject, SDO.isPartOf, config.dataset_uri))
        media.add_media(record)

    report.records_converted = len(records)
    return out
