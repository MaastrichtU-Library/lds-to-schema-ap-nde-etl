"""Config loading and validation (design D7, D11, D16; CLI spec "Configuration file")."""

from __future__ import annotations

import string
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from rdflib import URIRef

from .namespaces import DEFAULT_PREFIXES

# Value shapes implemented in code; the config selects them by name per field.
VALUE_SHAPES = frozenset(
    {
        "lang_literal",
        "first_lang_literal",
        "joined_lang_literal",
        "agent",
        "place",
        "defined_term",
        "property_value",
        "date",
    }
)

THUMBNAIL_PLACEHOLDERS = frozenset({"filename", "stem", "media_id", "item_id"})
IIIF_PLACEHOLDERS = frozenset({"item_id", "ark"})


class ConfigError(Exception):
    """The config file is missing, unreadable or invalid."""


@dataclass(frozen=True)
class FieldMapping:
    source: URIRef
    target: URIRef
    shape: str
    agent_type: URIRef | None = None
    property_id: str | None = None


@dataclass(frozen=True)
class TemplateMapping:
    label: str
    types: tuple[URIRef, ...]
    fields: tuple[FieldMapping, ...]


@dataclass(frozen=True)
class MediaConfig:
    thumbnail_url_template: str | None = None
    use_dump_thumbnail_urls: bool = False
    dump_thumbnail_size: str = "medium"
    iiif_manifest_template: str | None = None


@dataclass(frozen=True)
class Config:
    default_language: str
    dataset_uri: URIRef
    default_media_license: URIRef
    templates: dict[str, TemplateMapping]
    ark_resolver: str = "https://n2t.net/"
    license_map: dict[str, URIRef] = field(default_factory=dict)
    media: MediaConfig = field(default_factory=MediaConfig)
    named_graph: URIRef | None = None


def _expand(value: Any, prefixes: dict[str, str], where: str) -> URIRef:
    if not isinstance(value, str) or not value:
        raise ConfigError(f"{where}: expected a CURIE (e.g. schema:name) or an absolute IRI, got {value!r}")
    if value.startswith(("http://", "https://", "urn:")):
        return URIRef(value)
    prefix, sep, local = value.partition(":")
    if not sep or prefix not in prefixes:
        raise ConfigError(f"{where}: unknown prefix in {value!r}. Known prefixes: {', '.join(sorted(prefixes))}")
    return URIRef(prefixes[prefix] + local)


def _require(data: dict, key: str, where: str = "config") -> Any:
    if key not in data or data[key] in (None, ""):
        raise ConfigError(f"{where}: required key '{key}' is missing")
    return data[key]


def _check_iri(value: Any, key: str) -> URIRef:
    if not isinstance(value, str) or not value.startswith(("http://", "https://")):
        raise ConfigError(f"config: '{key}' must be an http(s) IRI, got {value!r}")
    return URIRef(value)


def _check_template(template: Any, key: str, allowed: frozenset[str]) -> str | None:
    if template is None:
        return None
    if not isinstance(template, str):
        raise ConfigError(f"config: '{key}' must be a string")
    try:
        names = {name for _, name, _, _ in string.Formatter().parse(template) if name is not None}
    except ValueError as exc:
        raise ConfigError(f"config: '{key}' is not a valid URL template: {exc}") from exc
    unknown = names - allowed
    if unknown:
        raise ConfigError(
            f"config: '{key}' uses unknown placeholder(s) {sorted(unknown)}; allowed: {sorted(allowed)}"
        )
    return template


def parse_config(data: Any, dataset_uri_override: str | None = None) -> Config:
    """Validate a parsed YAML document and build a Config."""
    if not isinstance(data, dict):
        raise ConfigError("config: the file must contain a YAML mapping")

    prefixes = dict(DEFAULT_PREFIXES)
    extra_prefixes = data.get("prefixes") or {}
    if not isinstance(extra_prefixes, dict):
        raise ConfigError("config: 'prefixes' must be a mapping of prefix to namespace IRI")
    prefixes.update({str(k): str(v) for k, v in extra_prefixes.items()})

    default_language = _require(data, "default_language")
    if not isinstance(default_language, str):
        raise ConfigError("config: 'default_language' must be a language tag such as 'en'")

    if dataset_uri_override:
        dataset_uri = _check_iri(dataset_uri_override, "--dataset-uri")
    else:
        dataset_uri = _check_iri(_require(data, "dataset_uri"), "dataset_uri")

    default_media_license = _check_iri(_require(data, "default_media_license"), "default_media_license")

    ark_resolver = data.get("ark_resolver") or "https://n2t.net/"
    _check_iri(ark_resolver, "ark_resolver")
    if not ark_resolver.endswith("/"):
        ark_resolver += "/"

    license_map_raw = data.get("license_map") or {}
    if not isinstance(license_map_raw, dict):
        raise ConfigError("config: 'license_map' must be a mapping")
    license_map = {str(k): _check_iri(v, f"license_map[{k}]") for k, v in license_map_raw.items()}

    media_raw = data.get("media") or {}
    if not isinstance(media_raw, dict):
        raise ConfigError("config: 'media' must be a mapping")
    media = MediaConfig(
        thumbnail_url_template=_check_template(
            media_raw.get("thumbnail_url_template"), "media.thumbnail_url_template", THUMBNAIL_PLACEHOLDERS
        ),
        use_dump_thumbnail_urls=bool(media_raw.get("use_dump_thumbnail_urls", False)),
        dump_thumbnail_size=str(media_raw.get("dump_thumbnail_size", "medium")),
        iiif_manifest_template=_check_template(
            media_raw.get("iiif_manifest_template"), "media.iiif_manifest_template", IIIF_PLACEHOLDERS
        ),
    )

    named_graph = data.get("named_graph")
    named_graph = _check_iri(named_graph, "named_graph") if named_graph else None

    templates_raw = _require(data, "templates")
    if not isinstance(templates_raw, dict) or not templates_raw:
        raise ConfigError("config: 'templates' must map at least one resource template label to a mapping")
    templates = {}
    for label, tdata in templates_raw.items():
        where = f"templates.{label}"
        if not isinstance(tdata, dict):
            raise ConfigError(f"{where}: must be a mapping")
        types = _require(tdata, "types", where)
        if not isinstance(types, list) or not types:
            raise ConfigError(f"{where}.types: must be a non-empty list")
        fields_raw = _require(tdata, "fields", where)
        if not isinstance(fields_raw, dict) or not fields_raw:
            raise ConfigError(f"{where}.fields: must be a non-empty mapping")
        fields = []
        for source, fdata in fields_raw.items():
            fwhere = f"{where}.fields.{source}"
            if not isinstance(fdata, dict):
                raise ConfigError(f"{fwhere}: must be a mapping with 'to' and 'as'")
            shape = _require(fdata, "as", fwhere)
            if shape not in VALUE_SHAPES:
                raise ConfigError(
                    f"{fwhere}: unknown value shape '{shape}'. Known shapes: {', '.join(sorted(VALUE_SHAPES))}"
                )
            property_id = fdata.get("property_id")
            if shape == "property_value" and not property_id:
                raise ConfigError(f"{fwhere}: value shape 'property_value' needs 'property_id'")
            agent_type = fdata.get("type")
            if agent_type is not None and shape != "agent":
                raise ConfigError(f"{fwhere}: 'type' is only allowed with value shape 'agent'")
            fields.append(
                FieldMapping(
                    source=_expand(source, prefixes, fwhere),
                    target=_expand(_require(fdata, "to", fwhere), prefixes, f"{fwhere}.to"),
                    shape=shape,
                    agent_type=_expand(agent_type, prefixes, f"{fwhere}.type") if agent_type else None,
                    property_id=str(property_id) if property_id else None,
                )
            )
        templates[str(label)] = TemplateMapping(
            label=str(label),
            types=tuple(_expand(t, prefixes, f"{where}.types") for t in types),
            fields=tuple(fields),
        )

    return Config(
        default_language=default_language,
        dataset_uri=dataset_uri,
        default_media_license=default_media_license,
        templates=templates,
        ark_resolver=ark_resolver,
        license_map=license_map,
        media=media,
        named_graph=named_graph,
    )


def load_config(path: Path, dataset_uri_override: str | None = None) -> Config:
    """Read and validate the YAML config file."""
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"Config file {path} is not valid YAML: {exc}") from exc
    return parse_config(data, dataset_uri_override)
