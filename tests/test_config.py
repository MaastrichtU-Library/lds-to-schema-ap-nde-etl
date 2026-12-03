from __future__ import annotations

import pytest
from rdflib import URIRef

from lds2apnde.config import ConfigError, load_config, parse_config
from lds2apnde.namespaces import SDO

from .conftest import DATASET_URI, EXAMPLE_CONFIG


def test_valid_config(config):
    assert config.default_language == "en"
    assert config.dataset_uri == URIRef(DATASET_URI)
    assert config.default_media_license == URIRef("http://rightsstatements.org/vocab/UND/1.0/")
    book = config.templates["Book"]
    assert book.types == (SDO.CreativeWork, SDO.Book)
    by_source = {f.source: f for f in book.fields}
    author = by_source[SDO.author]
    assert (author.target, author.shape, author.agent_type) == (SDO.creator, "agent", SDO.Person)
    assert by_source[SDO.manufacturer].agent_type is None
    assert by_source[SDO.isbn].property_id == "ISBN"
    assert by_source[URIRef("http://purl.org/ontology/bibo/shortDescription")].target == SDO.size


def test_example_config_file_loads():
    # The shipped example has a placeholder dataset URI, which is a valid IRI.
    config = load_config(EXAMPLE_CONFIG)
    assert "Book" in config.templates


def test_missing_dataset_uri(config_data):
    del config_data["dataset_uri"]
    with pytest.raises(ConfigError, match="dataset_uri"):
        parse_config(config_data)


def test_missing_dataset_uri_with_override(config_data):
    del config_data["dataset_uri"]
    config = parse_config(config_data, dataset_uri_override="https://n2t.net/ark:/27364/other")
    assert config.dataset_uri == URIRef("https://n2t.net/ark:/27364/other")


def test_dataset_uri_override_wins(config_data):
    config = parse_config(config_data, dataset_uri_override="https://n2t.net/ark:/27364/B")
    assert config.dataset_uri == URIRef("https://n2t.net/ark:/27364/B")


def test_unknown_value_shape(config_data):
    config_data["templates"]["Book"]["fields"]["schema:name"]["as"] = "fancy_literal"
    with pytest.raises(ConfigError, match="unknown value shape 'fancy_literal'"):
        parse_config(config_data)


@pytest.mark.parametrize("key", ["default_language", "default_media_license", "templates"])
def test_missing_required_key(config_data, key):
    del config_data[key]
    with pytest.raises(ConfigError, match=key):
        parse_config(config_data)


def test_property_value_needs_property_id(config_data):
    del config_data["templates"]["Book"]["fields"]["schema:isbn"]["property_id"]
    with pytest.raises(ConfigError, match="property_id"):
        parse_config(config_data)


def test_unknown_prefix(config_data):
    config_data["templates"]["Book"]["fields"]["foo:bar"] = {"to": "schema:name", "as": "lang_literal"}
    with pytest.raises(ConfigError, match="unknown prefix"):
        parse_config(config_data)


def test_unknown_url_placeholder(config_data):
    config_data["media"]["iiif_manifest_template"] = "https://example.org/iiif/{nope}/manifest"
    with pytest.raises(ConfigError, match="nope"):
        parse_config(config_data)


def test_mapping_change_in_config(config_data):
    config_data["templates"]["Book"]["fields"]["schema:abstract"]["to"] = "schema:description"
    config = parse_config(config_data)
    abstract = next(f for f in config.templates["Book"].fields if f.source == SDO.abstract)
    assert abstract.target == SDO.description


def test_config_file_not_found(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "missing.yaml")


def test_removed_thumbnail_keys_are_ignored(config_data):
    config_data["media"]["thumbnail_url_template"] = "https://example.org/{stem}.jpg"
    config_data["media"]["use_dump_thumbnail_urls"] = True
    config = parse_config(config_data)
    assert config.media.iiif_manifest_template.endswith("/iiif/3/{item_id}/manifest")
