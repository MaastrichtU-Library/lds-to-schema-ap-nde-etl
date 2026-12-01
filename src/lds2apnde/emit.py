"""Output serialization (design D13) and per-run output folders (design D17)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from rdflib import Graph, URIRef
from rdflib.plugins.serializers.nt import _nt_row

from .namespaces import EDTF, SDO

# --format value -> file extension
OUTPUT_FORMATS: dict[str, str] = {
    "nquads": ".nq",
    "turtle": ".ttl",
    "ntriples": ".nt",
    "jsonld": ".jsonld",
}
DEFAULT_FORMAT = "nquads"
RUN_FOLDER_FORMAT = "%Y-%m-%d_%H%M%S"
REPORT_NAME = "report.csv"


def serialize(graph: Graph, fmt: str, named_graph: URIRef | None = None) -> bytes:
    """Serialize deterministically. N-Triples and N-Quads lines are sorted."""
    if fmt in ("nquads", "ntriples"):
        rows = sorted(_nt_row(triple) for triple in graph)
        if fmt == "nquads" and named_graph is not None:
            suffix = f" {named_graph.n3()} .\n"
            rows = [row[: -len(" .\n")] + suffix for row in rows]
        return "".join(rows).encode("utf-8")
    graph.bind("schema", SDO)
    graph.bind("edtf", EDTF)
    if fmt == "turtle":
        return graph.serialize(format="turtle", encoding="utf-8")
    if fmt == "jsonld":
        return graph.serialize(format="json-ld", indent=2, encoding="utf-8")
    raise ValueError(f"Unknown output format: {fmt}")


def create_run_folder(base: Path, started: datetime) -> Path:
    """Create a new run folder named after the start time; never reuse an existing one."""
    base.mkdir(parents=True, exist_ok=True)
    name = started.strftime(RUN_FOLDER_FORMAT)
    candidate = base / name
    suffix = 1
    while True:
        try:
            candidate.mkdir()
            return candidate
        except FileExistsError:
            suffix += 1
            candidate = base / f"{name}_{suffix}"
