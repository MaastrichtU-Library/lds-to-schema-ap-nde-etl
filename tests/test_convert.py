from __future__ import annotations

from rdflib import BNode, URIRef
from rdflib.namespace import RDF

from lds2apnde.convert import convert
from lds2apnde.namespaces import O, SDO
from lds2apnde.report import Report

from .conftest import DATASET_URI

MERCATOR = URIRef("https://n2t.net/ark:/27364/d11fcd5")  # item 6343


def test_item_6343_has_exactly_the_mapped_predicates(source, config):
    out = convert(source, config, Report())
    assert set(out.predicates(MERCATOR, None)) == {
        RDF.type,
        SDO.name,
        SDO.size,
        SDO.creator,
        SDO.dateCreated,
        SDO.locationCreated,
        SDO.identifier,
        SDO.sdDatePublished,
        SDO.isPartOf,
        SDO.associatedMedia,
    }
    assert set(out.objects(MERCATOR, RDF.type)) == {SDO.CreativeWork, SDO.Book}
    assert set(out.objects(MERCATOR, SDO.isPartOf)) == {URIRef(DATASET_URI)}
    manifest = URIRef("https://digitalcollections.library.maastrichtuniversity.nl/iiif/3/6343/manifest")
    assert list(out.objects(MERCATOR, SDO.associatedMedia)) == [manifest]


def test_no_per_media_nodes(source, config):
    out = convert(source, config, Report())
    assert not any(isinstance(o, BNode) for o in out.objects(None, SDO.associatedMedia))
    assert not set(out.objects(None, RDF.type)) & {SDO.ImageObject, SDO.MediaObject}
    assert not set(out.predicates()) & {SDO.contentUrl, SDO.thumbnailUrl}


def test_profile_only(source, config):
    out = convert(source, config, Report())
    predicates = set(out.predicates())
    assert not any(str(p).startswith(str(O)) for p in predicates)
    assert not {SDO.publisher, SDO.bookEdition, SDO.inLanguage, SDO.volumeNumber, SDO.relatedLink} & predicates
    # schema:license appears only on the IIIF manifest, never on the record itself.
    assert (MERCATOR, SDO.license, None) not in out
    # 900002 has a literal schema:isPartOf "Some series": not passed through.
    synthetic = URIRef("https://n2t.net/ark:/27364/abc")
    assert set(out.objects(synthetic, SDO.isPartOf)) == {URIRef(DATASET_URI)}
    assert all(str(t).startswith(("https://schema.org/", "http://www.w3.org/")) for t in predicates)
    assert not any(str(o).startswith("https://digitalcollections.library.maastrichtuniversity.nl/api/") for o in out.objects())
    assert not any(str(s).startswith("https://digitalcollections.library.maastrichtuniversity.nl/api/") for s in out.subjects())


def test_records_and_dataset(source, config):
    report = Report()
    out = convert(source, config, report)
    assert (URIRef(DATASET_URI), RDF.type, SDO.Dataset) in out
    records = set(out.subjects(RDF.type, SDO.CreativeWork))
    assert records == {
        MERCATOR,
        URIRef("https://n2t.net/ark:/27364/d1umGjC"),  # 101000
        URIRef("https://n2t.net/ark:/27364/abc"),  # 900002
        URIRef("https://n2t.net/ark:/27364/nl1"),  # 900003
    }
    assert (report.items_selected, report.records_converted) == (5, 4)
