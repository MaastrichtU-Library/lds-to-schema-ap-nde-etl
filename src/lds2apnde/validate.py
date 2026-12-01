"""SHACL validation against the vendored, pinned SCHEMA-AP-NDE shapes (design D15)."""

from __future__ import annotations

from pathlib import Path

from pyshacl import validate as shacl_validate
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDF
from rdflib.term import Node

from . import report as r
from .namespaces import SDO, SH
from .report import Report

SHAPES_DIR = Path(__file__).resolve().parents[2] / "shapes"
SHAPES_FILE = SHAPES_DIR / "shacl.ttl"


def _record_of(graph: Graph, node: Node, records: set[Node]) -> Node:
    """Walk up from a focus node (e.g. a creator blank node) to the record that references it."""
    seen = set()
    current = node
    while current not in records and current not in seen:
        seen.add(current)
        parents = sorted(graph.subjects(None, current), key=str)
        if not parents:
            break
        current = parents[0]
    return current if current in records else node


def validate(graph: Graph, report: Report, record_ids: dict[URIRef, str], shapes_file: Path = SHAPES_FILE) -> int:
    """Validate the output graph. Every result goes into the report. Returns the number of violations."""
    shapes = Graph().parse(shapes_file, format="turtle")
    _, results, _ = shacl_validate(graph, shacl_graph=shapes, inference="none", allow_warnings=True)
    records = set(graph.subjects(RDF.type, SDO.CreativeWork))
    violations = 0
    rows = []
    for result in results.subjects(RDF.type, SH.ValidationResult):
        severity = results.value(result, SH.resultSeverity)
        rule = r.SHACL_VIOLATION if severity == SH.Violation else r.SHACL_WARNING
        violations += severity == SH.Violation
        focus = results.value(result, SH.focusNode)
        record = _record_of(graph, focus, records)
        path = results.value(result, SH.resultPath)
        value = results.value(result, SH.value)
        messages = [m for m in results.objects(result, SH.resultMessage) if isinstance(m, Literal)]
        message = next((m for m in messages if m.language in (None, "en")), messages[0] if messages else "")
        parts = []
        if path is not None:
            parts.append(f"path {graph.namespace_manager.normalizeUri(path) if isinstance(path, URIRef) else path}")
        if focus != record:
            parts.append(f"focus {focus.n3()}")
        if value is not None:
            parts.append(f"value {value.n3()}")
        parts.append(str(message))
        rows.append((str(record), record_ids.get(record, ""), rule, "; ".join(parts)))
    for row in sorted(rows):
        report.add(*row)
    return violations
