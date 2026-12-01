from __future__ import annotations

import pytest
from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import RDF, XSD

from lds2apnde import report as r
from lds2apnde.namespaces import EDTF, SDO
from lds2apnde.report import Report
from lds2apnde.select import select_items
from lds2apnde.shapers import Shaper, interpret_date
from lds2apnde.uris import build_records

from .conftest import API


def shape(source, config, item_id: str, sources: list[URIRef] | None = None):
    """Run the configured field shapers (optionally only some source fields) for one item."""
    report = Report()
    records, rewrite = build_records(source, config, select_items(source, config), report)
    [record] = [rec for rec in records if rec.item.uri == URIRef(API + f"items/{item_id}")]
    out = Graph()
    shaper = Shaper(source, config, report, rewrite, out)
    for mapping in record.item.template.fields:
        if sources is None or mapping.source in sources:
            shaper.apply(record, mapping)
    return out, record.subject, report, shaper, record


def objects(graph, subject, predicate):
    return set(graph.objects(subject, predicate))


def node_view(graph, node):
    """A comparable view of a term node: (types, names, sameAs)."""
    return (
        objects(graph, node, RDF.type),
        objects(graph, node, SDO.name),
        objects(graph, node, SDO.sameAs),
    )


# -- 4.1 language tagging and duplicates ---------------------------------------------------------


def test_untagged_name_gets_default_language(source, config):
    out, subject, *_ = shape(source, config, "6343", [SDO.name])
    assert objects(out, subject, SDO.name) == {
        Literal(
            "Gerardi Mercatoris Atlas sive cosmographicæ meditationes de fabrica mvndi et fabricati figvra",
            lang="en",
        )
    }


def test_existing_tag_preserved_and_one_name_per_language(source, config):
    out, subject, report, *_ = shape(source, config, "900003", [SDO.name, SDO.description])
    assert objects(out, subject, SDO.description) == {Literal("Verscheen driemaandelijks", lang="nl")}
    # One @nl and one @en name: both kept, nothing dropped.
    assert objects(out, subject, SDO.name) == {
        Literal("Driemaandelijks tijdschrift", lang="nl"),
        Literal("Quarterly journal", lang="en"),
    }
    assert r.DROPPED_DUPLICATE_VALUE not in report.rules()


def test_in_language_ignored(source, config):
    # 6343 has inLanguage French and Latin; its name is still tagged with the default language.
    out, subject, *_ = shape(source, config, "6343", [SDO.name])
    assert {lit.language for lit in objects(out, subject, SDO.name)} == {"en"}


def test_first_name_kept_and_second_reported(source, config):
    out, subject, report, *_ = shape(source, config, "101000", [SDO.name])
    assert objects(out, subject, SDO.name) == {
        Literal("L. Ivnii Moderati Colvmellae de re rvstica libri XII", lang="en")
    }
    [event] = [e for e in report.events if e.rule == r.DROPPED_DUPLICATE_VALUE]
    assert "Eiusdem de arboribus liber separatus ab alijs." in event.detail


def test_size_joined_in_isbd_style(source, config):
    out, subject, *_ = shape(source, config, "101000", [URIRef("http://purl.org/ontology/bibo/shortDescription")])
    assert objects(out, subject, SDO.size) == {Literal("498 p. ; in-8", lang="en")}


# -- 4.2 term nodes ------------------------------------------------------------------------------


def test_author_with_authority_uri(source, config):
    out, subject, *_ = shape(source, config, "6343", [SDO.author])
    views = [node_view(out, node) for node in objects(out, subject, SDO.creator)]
    assert (
        {SDO.Person},
        {Literal("Gerard Mercator", lang="en")},
        {URIRef("http://www.wikidata.org/entity/Q6353")},
    ) in views
    assert all(isinstance(node, BNode) for node in objects(out, subject, SDO.creator))


def test_printer_without_type(source, config):
    out, subject, *_ = shape(source, config, "6343", [SDO.manufacturer])
    [node] = objects(out, subject, SDO.creator)
    assert node_view(out, node) == (
        set(),
        {Literal("Henricus Hondius II", lang="en")},
        {URIRef("http://www.wikidata.org/entity/Q983261")},
    )


def test_literal_creator(source, config):
    out, subject, *_ = shape(source, config, "900002", [SDO.author])
    [node] = objects(out, subject, SDO.creator)
    assert node_view(out, node) == ({SDO.Person}, {Literal("Jansz, Jan", lang="en")}, set())


def test_place_with_first_label(source, config):
    out, subject, report, *_ = shape(source, config, "6343", [SDO.locationCreated])
    [node] = objects(out, subject, SDO.locationCreated)
    assert node_view(out, node) == (
        {SDO.Place},
        {Literal("Amsterdam", lang="en")},
        {URIRef("http://www.geonames.org/2759794")},
    )
    [event] = [e for e in report.events if e.rule == r.DROPPED_DUPLICATE_TERM_LABEL]
    assert "Amsterodami" in event.detail


def test_place_from_sws_geonames_is_canonicalised(source, config):
    out, subject, *_ = shape(source, config, "900003", [SDO.contentLocation])
    [node] = objects(out, subject, SDO.contentLocation)
    assert node_view(out, node) == (
        {SDO.Place},
        {Literal("Maastricht", lang="en")},
        {URIRef("http://www.geonames.org/2751283")},
    )


def test_keyword_becomes_defined_term_in_about(source, config):
    out, subject, *_ = shape(source, config, "900002", [SDO.keywords])
    [node] = objects(out, subject, SDO.about)
    assert node_view(out, node) == ({SDO.DefinedTerm}, {Literal("Roman villas", lang="en")}, set())


def test_unlabelled_genre_falls_back_to_uri(source, config):
    out, subject, report, *_ = shape(source, config, "900002", [SDO.genre])
    [node] = objects(out, subject, SDO.genre)
    uri = "http://vocab.getty.edu/aat/300028051"
    assert node_view(out, node) == ({SDO.DefinedTerm}, {Literal(uri, lang="und")}, {URIRef(uri)})
    [event] = [e for e in report.events if e.rule == r.FALLBACK_UNLABELLED_TERM]
    assert uri in event.detail


def test_uri_in_literal_field_uses_its_label(source, config):
    bibo_short = URIRef("http://purl.org/ontology/bibo/shortDescription")
    out, subject, report, *_ = shape(source, config, "900003", [bibo_short, SDO.abstract])
    assert objects(out, subject, SDO.size) == {Literal("maps ; 24 p.", lang="en")}
    # A URI without a label cannot become a literal: dropped and reported.
    assert objects(out, subject, SDO.abstract) == set()
    [event] = [e for e in report.events if e.rule == r.DROPPED_UNLABELLED_URI_VALUE]
    assert "unlabelled-abstract" in event.detail


def test_term_node_ids_are_deterministic(source, config):
    first, *_ = shape(source, config, "6343")
    second, *_ = shape(source, config, "6343")
    assert sorted(first) == sorted(second)
    assert any(isinstance(s, BNode) for s, _, _ in first)


# -- 4.3 identifiers and dates -------------------------------------------------------------------


def property_values(out, subject):
    return {
        (str(out.value(node, SDO.propertyID)), str(out.value(node, SDO.value)))
        for node in objects(out, subject, SDO.identifier)
        if (node, RDF.type, SDO.PropertyValue) in out
    }


def test_call_number_and_holding_library_dropped(source, config):
    out, subject, *_ = shape(source, config, "6343", [SDO.itemLocation])
    assert property_values(out, subject) == {("call number", "MU KPA 121")}
    assert not any("12500996" in str(o) for _, _, o in out)


def test_isbn(source, config):
    out, subject, *_ = shape(source, config, "900002", [SDO.isbn])
    assert property_values(out, subject) == {("ISBN", "9789012345678")}


def test_ark_identifier(source, config):
    out, subject, report, shaper, record = shape(source, config, "6343", [])
    shaper.ark_identifier(record)
    assert objects(out, subject, SDO.identifier) == {Literal("ark:/27364/d11fcd5")}


def test_year_kept(source, config):
    out, subject, *_ = shape(source, config, "6343", [SDO.datePublished])
    assert objects(out, subject, SDO.dateCreated) == {Literal("1628", datatype=XSD.gYear)}


def test_interval_as_edtf(source, config):
    out, subject, *_ = shape(source, config, "900002", [SDO.datePublished])
    assert objects(out, subject, SDO.dateCreated) == {Literal("1620/1625", datatype=EDTF.EDTF)}


def test_uninterpretable_date_dropped_and_reported(source, config):
    out, subject, report, *_ = shape(source, config, "900003", [SDO.datePublished])
    assert objects(out, subject, SDO.dateCreated) == set()
    [event] = [e for e in report.events if e.rule == r.DROPPED_UNINTERPRETABLE_DATE]
    assert "circa 1700" in event.detail


def test_record_change_date(source, config):
    out, subject, report, shaper, record = shape(source, config, "6343", [])
    shaper.sd_date_published(record)
    assert objects(out, subject, SDO.sdDatePublished) == {
        Literal("2025-11-06T21:20:10+00:00", datatype=XSD.dateTime)
    }


def test_change_date_falls_back_to_created(source, config):
    out, subject, report, shaper, record = shape(source, config, "900002", [])
    shaper.sd_date_published(record)
    assert objects(out, subject, SDO.sdDatePublished) == {
        Literal("2024-02-03T04:05:06+00:00", datatype=XSD.dateTime)
    }
    assert r.FALLBACK_SD_DATE_FROM_CREATED in report.rules()


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Literal("1628", datatype=XSD.gYear), Literal("1628", datatype=XSD.gYear)),
        (Literal("1628-05", datatype=XSD.gYearMonth), Literal("1628-05", datatype=XSD.gYearMonth)),
        (Literal("1628-05-03", datatype=XSD.date), Literal("1628-05-03", datatype=XSD.date)),
        (Literal("1628"), Literal("1628", datatype=XSD.gYear)),
        (Literal("1628-05", datatype=XSD.string), Literal("1628-05", datatype=XSD.gYearMonth)),
        (Literal("1628-05-03"), Literal("1628-05-03", datatype=XSD.date)),
        (Literal("1620/1625"), Literal("1620/1625", datatype=EDTF.EDTF)),
        (Literal("1750?"), Literal("1750?", datatype=EDTF.EDTF)),
        (Literal("1750~"), Literal("1750~", datatype=EDTF.EDTF)),
        (Literal("17XX"), Literal("17XX", datatype=EDTF.EDTF)),
        (Literal("1620/.."), Literal("1620/..", datatype=EDTF.EDTF)),
        (Literal("circa 1700"), None),
        (Literal("1628-13"), None),
        (Literal("2025-11-06T21:20:10+00:00", datatype=XSD.dateTime), None),
        (URIRef("http://example.org/date"), None),
    ],
)
def test_interpret_date(value, expected):
    assert interpret_date(value) == expected
