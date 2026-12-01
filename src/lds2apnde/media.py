"""associatedMedia nodes, license resolution and the IIIF manifest entry (design D8, D9)."""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDF
from rdflib.term import Node

from . import report as r
from .config import Config
from .load import SourceGraph
from .namespaces import CC, O, SDO
from .report import Report
from .shapers import node_id
from .uris import Record, canonicalise

IIIF_ENCODING_FORMAT = 'application/ld+json;profile="http://iiif.io/api/presentation/3/context.json"'

# Canonical URIs that are licenses or rights statements in their own right (accepted without a map entry).
_KNOWN_LICENSE = re.compile(r"^(http://creativecommons\.org/(licenses|publicdomain)/|https?://rightsstatements\.org/vocab/)")


def _local_name(uri: Node) -> str:
    return re.split(r"[#/]", str(uri))[-1]


class MediaBuilder:
    def __init__(self, source: SourceGraph, config: Config, report: Report, out: Graph) -> None:
        self.source = source
        self.config = config
        self.report = report
        self.out = out

    # -- licenses ------------------------------------------------------------------------------

    def resolve_license(self, record: Record) -> URIRef:
        """D8: first match wins over the item's schema:license values; else the default (reported)."""
        values = self.source.values(record.item.uri, SDO.license)
        license_map = self.config.license_map
        # 1. a URI, canonicalised, looked up in the license map (or already a license URI)
        for value in values:
            if isinstance(value, URIRef):
                canonical = canonicalise(value)
                if str(canonical) in license_map:
                    return license_map[str(canonical)]
                if _KNOWN_LICENSE.match(str(canonical)):
                    return canonical
        # 2. a URI of a license item in the dump, via its cc:attributionURL
        for value in values:
            if isinstance(value, URIRef):
                attribution = self.source.value(value, CC.attributionURL)
                if attribution is not None:
                    canonical = canonicalise(URIRef(str(attribution).strip()))
                    return license_map.get(str(canonical), canonical)
        # 3. a literal looked up in the license map
        for value in values:
            if isinstance(value, Literal) and str(value).strip() in license_map:
                return license_map[str(value).strip()]
        # 4. the default
        detail = ", ".join(v.n3() for v in values) if values else "no schema:license"
        self.report.add(
            record.subject,
            record.item.omeka_id,
            r.FALLBACK_DEFAULT_LICENSE,
            f"{self.config.default_media_license} (source: {detail})",
        )
        return self.config.default_media_license

    # -- media ---------------------------------------------------------------------------------

    def thumbnail_url(self, record: Record, media: URIRef) -> URIRef | None:
        media_config = self.config.media
        if media_config.use_dump_thumbnail_urls:
            for holder in self.source.values(media, O.thumbnail_urls):
                for predicate, value in self.source.graph.predicate_objects(holder):
                    if _local_name(predicate) == media_config.dump_thumbnail_size and str(value).startswith("http"):
                        return URIRef(str(value))
        template = media_config.thumbnail_url_template
        if not template:
            return None
        filename = self.source.literal_str(media, O.filename)
        fields = {
            "media_id": self.source.literal_str(media, O.id),
            "item_id": record.item.omeka_id,
            "filename": filename,
            "stem": str(PurePosixPath(filename).with_suffix("")) if filename else None,
        }
        try:
            url = template.format_map({k: v for k, v in fields.items() if v})
        except KeyError:
            return None  # a needed field is missing for this media (e.g. no file)
        return URIRef(url)

    def add_media(self, record: Record) -> None:
        media_items = [m for m in self.source.values(record.item.uri, O.media) if isinstance(m, URIRef)]
        if not media_items:
            return
        license_uri = self.resolve_license(record)
        for media in media_items:
            node = node_id(record.subject, SDO.associatedMedia, media)
            self.out.add((record.subject, SDO.associatedMedia, node))
            media_type = self.source.literal_str(media, O.media_type) or ""
            if media_type.startswith("image/"):
                self.out.add((node, RDF.type, SDO.ImageObject))
            self.out.add((node, RDF.type, SDO.MediaObject))
            original_url = self.source.literal_str(media, O.original_url)
            if original_url:
                self.out.add((node, SDO.contentUrl, URIRef(original_url)))
            thumbnail = self.thumbnail_url(record, media)
            if thumbnail is not None:
                self.out.add((node, SDO.thumbnailUrl, thumbnail))
            self.out.add((node, SDO.license, license_uri))

        template = self.config.media.iiif_manifest_template
        if template:
            manifest = URIRef(template.format(item_id=record.item.omeka_id, ark=record.ark))
            self.out.add((record.subject, SDO.associatedMedia, manifest))
            self.out.add((manifest, SDO.encodingFormat, Literal(IIIF_ENCODING_FORMAT)))
            self.out.add((manifest, SDO.license, license_uri))
