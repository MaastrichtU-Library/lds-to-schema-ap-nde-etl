from __future__ import annotations

import dataclasses

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import RDF

from lds2apnde import report as r
from lds2apnde.config import parse_config
from lds2apnde.media import IIIF_ENCODING_FORMAT, MediaBuilder
from lds2apnde.namespaces import O, SDO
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


# -- 5.2 media nodes and IIIF ------------------------------------------------------------------------


def test_image_media_nodes(source, config):
    builder, record, out, _ = build(source, config, "6343")
    builder.add_media(record)
    nodes = media_nodes(out, record.subject)
    assert len(nodes) == 3  # the fixture keeps 3 of the item's media
    contents = {out.value(n, SDO.contentUrl) for n in nodes}
    assert URIRef(SITE + "files/original/6343/MU_KPA_121_deel_2_-_0001.jpg") in contents
    for node in nodes:
        assert set(out.objects(node, RDF.type)) == {SDO.ImageObject, SDO.MediaObject}
        assert set(out.objects(node, SDO.license)) == {CC_BY}
        content = str(out.value(node, SDO.contentUrl))
        thumbnail = str(out.value(node, SDO.thumbnailUrl))
        assert isinstance(out.value(node, SDO.contentUrl), URIRef)
        assert thumbnail == content.replace("/files/original/", "/files/medium/")


def test_non_image_media_and_png_thumbnail(source, config):
    builder, record, out, _ = build(source, config, "900002")
    builder.add_media(record)
    by_content = {str(out.value(n, SDO.contentUrl)): n for n in media_nodes(out, record.subject)}
    pdf = by_content[SITE + "files/original/fed321cba.pdf"]
    png = by_content[SITE + "files/original/abc123def.png"]
    assert set(out.objects(pdf, RDF.type)) == {SDO.MediaObject}
    assert set(out.objects(png, RDF.type)) == {SDO.ImageObject, SDO.MediaObject}
    # Omeka thumbnails are always JPEGs.
    assert out.value(png, SDO.thumbnailUrl) == URIRef(SITE + "files/medium/abc123def.jpg")


def test_iiif_manifest_entry(source, config):
    builder, record, out, _ = build(source, config, "6343")
    builder.add_media(record)
    manifest = URIRef(SITE + "iiif/3/6343/manifest")
    assert (record.subject, SDO.associatedMedia, manifest) in out
    assert out.value(manifest, SDO.encodingFormat) == Literal(IIIF_ENCODING_FORMAT)
    assert set(out.objects(manifest, SDO.license)) == {CC_BY}


def test_no_iiif_without_template(source, config):
    config = dataclasses.replace(config, media=dataclasses.replace(config.media, iiif_manifest_template=None))
    builder, record, out, _ = build(source, config, "6343")
    builder.add_media(record)
    assert all(isinstance(n, BNode) for n in out.objects(record.subject, SDO.associatedMedia))


def test_no_media_no_license_event(source, config):
    # A record without media gets no associatedMedia and no default-license event.
    item = SelectedItem(URIRef(API + "items/2214"), "2214", config.templates["Book"])
    record = Record(item, "ark:/x", URIRef("https://n2t.net/ark:/x"))
    report = Report()
    out = Graph()
    MediaBuilder(source, config, report, out).add_media(record)
    assert len(out) == 0 and report.events == []


def test_dump_thumbnail_urls_when_enabled(config):
    from lds2apnde.load import SourceGraph
    from rdflib import Dataset

    ds = Dataset(default_union=True)
    item, media, holder = URIRef(API + "items/1"), URIRef(API + "media/2"), BNode("tn")
    triples = [
        (item, O.media, media),
        (media, O.media_type, Literal("image/jpeg")),
        (media, O.filename, Literal("abc.jpg")),
        (media, O.thumbnail_urls, holder),
        (holder, O.medium, Literal("https://example.org/thumb/medium/abc.jpg")),
    ]
    for triple in triples:
        ds.add(triple)
    source = SourceGraph(ds, {t: i for i, t in enumerate(triples)})
    media_config = dataclasses.replace(config.media, use_dump_thumbnail_urls=True)
    config = dataclasses.replace(config, media=media_config)
    record = Record(SelectedItem(item, "1", config.templates["Book"]), "ark:/1", URIRef("https://n2t.net/ark:/1"))
    builder = MediaBuilder(source, config, Report(), Graph())
    assert builder.thumbnail_url(record, media) == URIRef("https://example.org/thumb/medium/abc.jpg")
    # Without a usable value in the dump, the template is used.
    ds.remove((holder, O.medium, None))
    assert builder.thumbnail_url(record, media) == URIRef(SITE + "files/medium/abc.jpg")
