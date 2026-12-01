from __future__ import annotations

import pytest
from rdflib import URIRef

from lds2apnde import report as r
from lds2apnde.report import Report
from lds2apnde.select import select_items
from lds2apnde.uris import ark_of, build_records, canonicalise

from .conftest import API


def test_ark_becomes_subject(source, config):
    records, _ = build_records(source, config, select_items(source, config), Report())
    by_item = {rec.item.uri: rec for rec in records}
    rec = by_item[URIRef(API + "items/6343")]
    assert rec.subject == URIRef("https://n2t.net/ark:/27364/d11fcd5")
    assert rec.ark == "ark:/27364/d11fcd5"


def test_item_without_ark_skipped_and_reported(source, config):
    report = Report()
    records, _ = build_records(source, config, select_items(source, config), report)
    assert URIRef(API + "items/900001") not in {rec.item.uri for rec in records}
    [event] = [e for e in report.events if e.rule == r.SKIPPED_NO_ARK]
    assert (event.item, event.omeka_id) == (API + "items/900001", "900001")
    assert "MU 999" in event.detail


def test_non_ark_identifiers_ignored_for_subject(source):
    # 900002 has dc:identifier "MU 123" before "ark:/27364/abc".
    assert ark_of(source, URIRef(API + "items/900002")) == "ark:/27364/abc"


def test_uri_map_rewrites_item_uris(source, config):
    _, rewrite = build_records(source, config, select_items(source, config), Report())
    assert rewrite(URIRef(API + "items/101000")) == URIRef("https://n2t.net/ark:/27364/d1umGjC")
    # A non-selected item that has an ARK is mapped too, so its API URI is never published.
    assert rewrite(URIRef(API + "items/900004")) == URIRef("https://n2t.net/ark:/27364/notabook")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # Wikidata
        ("https://www.wikidata.org/wiki/Q260921", "http://www.wikidata.org/entity/Q260921"),
        ("https://www.wikidata.org/entity/Q6353", "http://www.wikidata.org/entity/Q6353"),
        ("http://www.wikidata.org/entity/Q6353", "http://www.wikidata.org/entity/Q6353"),
        # Creative Commons
        ("https://creativecommons.org/licenses/by/4.0/deed.nl", "http://creativecommons.org/licenses/by/4.0/"),
        ("https://creativecommons.org/licenses/by/4.0/", "http://creativecommons.org/licenses/by/4.0/"),
        ("https://creativecommons.org/licenses/by-sa/4.0", "http://creativecommons.org/licenses/by-sa/4.0/"),
        ("http://creativecommons.org/publicdomain/zero/1.0/legalcode", "http://creativecommons.org/publicdomain/zero/1.0/"),
        # GeoNames
        ("http://www.geonames.org/2759794", "http://www.geonames.org/2759794"),
        ("https://sws.geonames.org/12500996/", "http://www.geonames.org/12500996"),
        ("http://sws.geonames.org/12500996/", "http://www.geonames.org/12500996"),
        ("https://www.geonames.org/2759794/amsterdam.html", "http://www.geonames.org/2759794"),
        ("https://www.geonames.org/2759794/", "http://www.geonames.org/2759794"),
        # Left unchanged: LoC, VIAF, STCN and anything else
        ("http://id.loc.gov/vocabulary/iso639-1/la", "http://id.loc.gov/vocabulary/iso639-1/la"),
        ("http://viaf.org/viaf/153744642", "http://viaf.org/viaf/153744642"),
        ("http://data.bibliotheken.nl/id/thes/p075567842", "http://data.bibliotheken.nl/id/thes/p075567842"),
        ("http://vocab.getty.edu/aat/300028051", "http://vocab.getty.edu/aat/300028051"),
    ],
)
def test_canonicalise(value, expected):
    assert canonicalise(URIRef(value)) == URIRef(expected)
