from __future__ import annotations

import gzip
import shutil
from pathlib import Path

import pytest
from rdflib import Literal, URIRef
from rdflib.namespace import XSD

from lds2apnde.load import InputError, detect_format, load, strip_extensions
from lds2apnde.namespaces import BIBO, O, SDO

from .conftest import API, FIXTURES

ITEM_101000 = URIRef(API + "items/101000")
EXPECTED_NAMES = [
    Literal("L. Ivnii Moderati Colvmellae de re rvstica libri XII", datatype=XSD.string),
    Literal("Eiusdem de arboribus liber separatus ab alijs.", datatype=XSD.string),
]
EXPECTED_SIZES = [Literal("498 p.", datatype=XSD.string), Literal("in-8", datatype=XSD.string)]


@pytest.fixture
def nt_gz(tmp_path) -> Path:
    target = tmp_path / "sample.nt.gz"
    with open(FIXTURES / "sample.nt", "rb") as src, gzip.open(target, "wb") as dst:
        shutil.copyfileobj(src, dst)
    return target


@pytest.mark.parametrize("name", ["sample.ttl", "sample.nt", "gz"])
def test_document_order_preserved(name, nt_gz):
    path = nt_gz if name == "gz" else FIXTURES / name
    source = load(path)
    assert source.values(ITEM_101000, SDO.name) == EXPECTED_NAMES
    assert source.values(ITEM_101000, BIBO.shortDescription) == EXPECTED_SIZES
    assert source.values(URIRef("http://www.geonames.org/2759794"), O.label) == [
        Literal("Amsterdam", datatype=XSD.string),
        Literal("Amsterodami", datatype=XSD.string),
    ]


def test_all_formats_give_same_triples(nt_gz):
    ttl = load(FIXTURES / "sample.ttl")
    assert list(ttl.triples_in_order()) == list(load(nt_gz).triples_in_order())


def test_input_format_flag_overrides_extension(tmp_path):
    odd = tmp_path / "dump.data"
    shutil.copy(FIXTURES / "sample.nt", odd)
    assert len(load(odd, input_format="ntriples")) == len(load(FIXTURES / "sample.nt"))


def test_unknown_extension_asks_for_input_format(tmp_path):
    odd = tmp_path / "dump.data"
    odd.write_text("")
    with pytest.raises(InputError, match="--input-format"):
        load(odd)


def test_missing_input(tmp_path):
    with pytest.raises(InputError, match="not found"):
        load(tmp_path / "nope.ttl")


@pytest.mark.parametrize(
    ("filename", "fmt"),
    [("dump.ttl", "turtle"), ("dump.nt.gz", "nt"), ("dump.nq", "nquads"), ("dump.jsonld", "json-ld"), ("dump.rdf", "xml")],
)
def test_detect_format(filename, fmt):
    assert detect_format(Path(filename)) == fmt


@pytest.mark.parametrize(
    ("filename", "stem"),
    [("roman-villas.ttl", "roman-villas"), ("roman-villas.nt.gz", "roman-villas"), ("dump.NT.GZ", "dump"), ("x.data", "x.data")],
)
def test_strip_extensions(filename, stem):
    assert strip_extensions(Path(filename))[0] == stem
