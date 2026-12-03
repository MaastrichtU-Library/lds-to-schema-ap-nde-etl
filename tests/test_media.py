from __future__ import annotations

import dataclasses

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import RDF

from lds2apnde import report as r
from lds2apnde.config import parse_config
from lds2apnde.media import IIIF_ENCODING_FORMAT, MediaBuilder
from lds2apnde.namespaces import SDO
from lds2apnde.report import Report
from lds2apnde.select import SelectedItem, select_items
from lds2apnde.uris import Record, build_records

from .conftest import API

CC_BY = URIRef("http://creativecommons.org/licenses/by/4.0/")
UND = URIRef("http://rightsstatements.org/vocab/UND/1.0/")
SITE = "https://digitalcollections.library.maastrichtuniversity.nl/"


def build(source, config, item_id: str):
    report = Report()
    records, _ = build_records(source, config, select_items(source, config), report)
    [record] = [rec for rec in records if rec.item.uri == URIRef(API + f"items/{item_id}")]
    out = Graph()
    builder = MediaBuilder(source, config, report, out)
    return builder, record, out, report


def media_nodes(out, subject):
    return [n for n in out.objects(subject, SDO.associatedMedia) if isinstance(n, BNode)]


# -- 5.1 license chain -----------------------------------------------------------------------------


def test_wikidata_wiki_license_mapped(source, config):
    # 6343: schema:license <https://www.wikidata.org/wiki/Q20007257>
    builder, record, _, report = build(source, config, "6343")
    assert builder.resolve_license(record) == CC_BY
    assert r.FALLBACK_DEFAULT_LICENSE not in report.rules()


def test_license_via_omeka_license_item(source, config_data):
    # 900002: schema:license <…/api/items/2214>, which has cc:attributionURL <https://…/by/4.0/>.
    # Without a map entry for it, the canonical attribution URL is used.
    config = parse_config(config_data)
    builder, record, _, _ = build(source, config, "900002")
    assert builder.resolve_license(record) == CC_BY


def test_literal_license_mapped(source, config):
    builder, record, _, _ = build(source, config, "900003")  # schema:license "CC-BY"
    assert builder.resolve_license(record) == CC_BY


def test_no_license_gets_default_and_is_reported(source, config):
    builder, record, _, report = build(source, config, "101000")  # no schema:license
    assert builder.resolve_license(record) == UND
    [event] = [e for e in report.events if e.rule == r.FALLBACK_DEFAULT_LICENSE]
    assert event.omeka_id == "101000"
    assert "no schema:license" in event.detail


def test_unmapped_wikidata_license_falls_back(source, config_data):
    config_data["license_map"] = {}
    builder, record, _, report = build(source, parse_config(config_data), "6343")
    assert builder.resolve_license(record) == UND
    assert r.FALLBACK_DEFAULT_LICENSE in report.rules()


# -- 9.1 manifest-only associatedMedia ----------------------------------------------------------------


def test_manifest_is_the_only_associated_media(source, config):
    builder, record, out, _ = build(source, config, "6343")
    builder.add_media(record)
    manifest = URIRef(SITE + "iiif/3/6343/manifest")
    assert list(out.objects(record.subject, SDO.associatedMedia)) == [manifest]
    assert out.value(manifest, SDO.encodingFormat) == Literal(IIIF_ENCODING_FORMAT)
    assert set(out.objects(manifest, SDO.license)) == {CC_BY}


def test_no_nodes_for_individual_media(source, config):
    builder, record, out, _ = build(source, config, "900002")  # an image and a PDF media
    builder.add_media(record)
    assert not any(isinstance(o, BNode) for o in out.objects())
    assert not set(out.predicates()) & {SDO.contentUrl, SDO.thumbnailUrl}
    assert not set(out.objects(None, RDF.type)) & {SDO.ImageObject, SDO.MediaObject}
    assert list(out.objects(record.subject, SDO.associatedMedia)) == [URIRef(SITE + "iiif/3/900002/manifest")]


def test_no_manifest_template_no_associated_media(source, config):
    config = dataclasses.replace(config, media=dataclasses.replace(config.media, iiif_manifest_template=None))
    builder, record, out, report = build(source, config, "101000")
    builder.add_media(record)
    assert len(out) == 0
    assert r.FALLBACK_DEFAULT_LICENSE not in report.rules()


def test_item_without_media_gets_no_associated_media(source, config):
    item = SelectedItem(URIRef(API + "items/2214"), "2214", config.templates["Book"])
    record = Record(item, "ark:/x", URIRef("https://n2t.net/ark:/x"))
    report = Report()
    out = Graph()
    MediaBuilder(source, config, report, out).add_media(record)
    assert len(out) == 0 and report.events == []
