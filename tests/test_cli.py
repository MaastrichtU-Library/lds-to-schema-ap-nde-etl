from __future__ import annotations

import csv
import gzip
import json
import shutil
from datetime import datetime
from pathlib import Path

import pytest
import yaml
from rdflib import Dataset, Graph, URIRef

from lds2apnde import report as r
from lds2apnde.cli import EXIT_FAILED, EXIT_OK, EXIT_USAGE, main
from lds2apnde.namespaces import SDO

from .conftest import FIXTURES

T0 = datetime(2026, 12, 1, 14, 30, 5)
DUMP = FIXTURES / "sample.ttl"


def run(tmp_path, config_file, *extra, input_path=DUMP, now=T0, out="out"):
    return main([str(input_path), "--config", str(config_file), "--output-dir", str(tmp_path / out), *extra], now=now)


def read_report(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# -- 6.2 formats and CLI wiring ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fmt", "ext", "parse_as"),
    [(None, ".nq", "nquads"), ("turtle", ".ttl", "turtle"), ("ntriples", ".nt", "nt"), ("jsonld", ".jsonld", "json-ld")],
)
def test_each_format_is_produced(tmp_path, config_file, fmt, ext, parse_as):
    extra = ["--format", fmt] if fmt else []
    assert run(tmp_path, config_file, *extra) == EXIT_OK
    dump = tmp_path / "out" / "2026-12-01_143005" / f"sample{ext}"
    graph = Dataset() if parse_as == "nquads" else Graph()
    graph.parse(dump, format=parse_as)
    assert (URIRef("https://n2t.net/ark:/27364/d11fcd5"), None, None) in graph
    if fmt == "jsonld":
        json.loads(dump.read_text(encoding="utf-8"))


def test_two_runs_give_identical_nquads(tmp_path, config_file):
    assert run(tmp_path, config_file, now=T0) == EXIT_OK
    assert run(tmp_path, config_file, now=datetime(2026, 12, 1, 14, 31, 0)) == EXIT_OK
    first = (tmp_path / "out" / "2026-12-01_143005" / "sample.nq").read_bytes()
    second = (tmp_path / "out" / "2026-12-01_143100" / "sample.nq").read_bytes()
    assert first == second and first


def test_named_graph(tmp_path, config_data):
    config_data["named_graph"] = "https://n2t.net/ark:/27364/graph"
    config_file = tmp_path / "config.yaml"
    config_file.write_text(yaml.safe_dump(config_data), encoding="utf-8")
    assert run(tmp_path, config_file) == EXIT_OK
    lines = (tmp_path / "out" / "2026-12-01_143005" / "sample.nq").read_text(encoding="utf-8").splitlines()
    assert lines and all(line.endswith(" <https://n2t.net/ark:/27364/graph> .") for line in lines)


def test_dataset_uri_override(tmp_path, config_file):
    assert run(tmp_path, config_file, "--dataset-uri", "https://n2t.net/ark:/27364/B") == EXIT_OK
    graph = Dataset()
    graph.parse(tmp_path / "out" / "2026-12-01_143005" / "sample.nq", format="nquads")
    parts = set(graph.objects(None, SDO.isPartOf))
    assert parts == {URIRef("https://n2t.net/ark:/27364/B")}


def test_missing_input(tmp_path, config_file, capsys):
    assert run(tmp_path, config_file, input_path=tmp_path / "nope.ttl") == EXIT_USAGE
    assert "nope.ttl" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_input_format_flag(tmp_path, config_file):
    odd = tmp_path / "dump.data"
    shutil.copy(FIXTURES / "sample.nt", odd)
    assert run(tmp_path, config_file, "--input-format", "ntriples", input_path=odd) == EXIT_OK
    assert (tmp_path / "out" / "2026-12-01_143005" / "dump.data.nq").is_file()


# -- 6.3 per-run output folder ----------------------------------------------------------------------


def test_run_folder_with_dump_and_report(tmp_path, config_file):
    assert run(tmp_path, config_file) == EXIT_OK
    run_dir = tmp_path / "out" / "2026-12-01_143005"
    assert sorted(p.name for p in run_dir.iterdir()) == ["report.csv", "sample.nq"]
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["2026-12-01_143005"]


def test_dump_name_from_compressed_input(tmp_path, config_file):
    gz = tmp_path / "dump.nt.gz"
    with open(FIXTURES / "sample.nt", "rb") as src, gzip.open(gz, "wb") as dst:
        shutil.copyfileobj(src, dst)
    assert run(tmp_path, config_file, "--format", "turtle", input_path=gz) == EXIT_OK
    assert (tmp_path / "out" / "2026-12-01_143005" / "dump.ttl").is_file()


def test_two_runs_in_the_same_second(tmp_path, config_file):
    assert run(tmp_path, config_file) == EXIT_OK
    first = tmp_path / "out" / "2026-12-01_143005"
    before = {p.name: p.read_bytes() for p in first.iterdir()}
    assert run(tmp_path, config_file) == EXIT_OK
    assert run(tmp_path, config_file) == EXIT_OK
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        "2026-12-01_143005",
        "2026-12-01_143005_2",
        "2026-12-01_143005_3",
    ]
    assert {p.name: p.read_bytes() for p in first.iterdir()} == before


def test_missing_base_folder_is_created(tmp_path, config_file):
    assert run(tmp_path, config_file, out="a/b/c") == EXIT_OK
    assert (tmp_path / "a" / "b" / "c" / "2026-12-01_143005" / "sample.nq").is_file()


def test_default_base_folder_is_output_in_cwd(tmp_path, config_file, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main([str(DUMP), "--config", str(config_file)], now=T0) == EXIT_OK
    assert (tmp_path / "output" / "2026-12-01_143005" / "sample.nq").is_file()


@pytest.mark.parametrize("problem", ["bad_config", "unknown_format"])
def test_error_before_processing_creates_no_folder(tmp_path, config_file, problem, capsys):
    if problem == "bad_config":
        config_file.write_text("default_language: en\n", encoding="utf-8")
        status = run(tmp_path, config_file)
    else:
        odd = tmp_path / "dump.data"
        shutil.copy(FIXTURES / "sample.nt", odd)
        status = run(tmp_path, config_file, input_path=odd)
    assert status == EXIT_USAGE
    assert "error" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_summary_names_run_folder(tmp_path, config_file, capsys):
    assert run(tmp_path, config_file) == EXIT_OK
    err = capsys.readouterr().err
    assert "Records converted: 4" in err
    assert err.rstrip().endswith(str(tmp_path / "out" / "2026-12-01_143005"))


# -- 6.4 run report -----------------------------------------------------------------------------------


def test_report_rows(tmp_path, config_file):
    assert run(tmp_path, config_file) == EXIT_OK
    rows = read_report(tmp_path / "out" / "2026-12-01_143005" / "report.csv")
    assert list(rows[0]) == ["item", "omeka_id", "rule", "detail"]
    by_rule = {}
    for row in rows:
        by_rule.setdefault(row["rule"], []).append(row)
    [skipped] = by_rule[r.SKIPPED_NO_ARK]
    assert skipped["item"].endswith("/api/items/900001")
    [dropped_name] = by_rule[r.DROPPED_DUPLICATE_VALUE]
    assert dropped_name["omeka_id"] == "101000" and "Eiusdem" in dropped_name["detail"]
    [default_license] = by_rule[r.FALLBACK_DEFAULT_LICENSE]
    assert default_license["omeka_id"] == "101000"
    assert {r.SHACL_VIOLATION, r.SHACL_WARNING, r.ERROR}.isdisjoint(by_rule)


def test_clean_run_has_no_event_rows(tmp_path, config_file, capsys):
    # Only item 6343, with its labels, a mapped license and no duplicates per language: nothing to report.
    def keep(line: str) -> bool:
        subject = line.split(" ", 1)[0]
        if "Amsterodami" in line:  # the second Amsterdam label would be reported as dropped
            return False
        return (
            subject.endswith(("/api/items/6343>", "/api/items/2214>"))
            or "/api/media/" in subject
            or "/api/resource_templates/" in subject
            or "<http://omeka.org/s/vocabs/o#label>" in line
        )

    clean = tmp_path / "clean.nt"
    lines = (FIXTURES / "sample.nt").read_text(encoding="utf-8").splitlines(keepends=True)
    clean.write_text("".join(line for line in lines if keep(line)), encoding="utf-8")
    assert run(tmp_path, config_file, input_path=clean) == EXIT_OK
    assert read_report(tmp_path / "out" / "2026-12-01_143005" / "report.csv") == []
    err = capsys.readouterr().err
    assert "Records converted: 1" in err and "Report events: none" in err


# -- 7.1 validation ---------------------------------------------------------------------------------


def test_fixture_output_validates(tmp_path, config_file):
    assert run(tmp_path, config_file, "--validate") == EXIT_OK
    rows = read_report(tmp_path / "out" / "2026-12-01_143005" / "report.csv")
    assert r.SHACL_VIOLATION not in {row["rule"] for row in rows}


def test_broken_record_fails_validation(tmp_path, config_data):
    # Map schema:name to a non-AP property: the Book records then have no name.
    config_data["templates"]["Book"]["fields"]["schema:name"]["to"] = "schema:alternateName"
    config_file = tmp_path / "config.yaml"
    config_file.write_text(yaml.safe_dump(config_data), encoding="utf-8")
    assert run(tmp_path, config_file, "--validate") == EXIT_FAILED
    run_dir = tmp_path / "out" / "2026-12-01_143005"
    assert (run_dir / "sample.nq").is_file()
    violations = [row for row in read_report(run_dir / "report.csv") if row["rule"] == r.SHACL_VIOLATION]
    assert {row["omeka_id"] for row in violations} == {"6343", "101000", "900002", "900003"}
    assert all("schema:name" in row["detail"] for row in violations)
