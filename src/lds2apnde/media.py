"""associatedMedia: the item's IIIF manifest only, with its resolved license (design D8, D9).

Individual Omeka media are not emitted; the manifest already lists them.
"""

from __future__ import annotations

import re

from rdflib import Graph, Literal, URIRef

from . import report as r
from .config import Config
from .load import SourceGraph
from .namespaces import CC, O, SDO
from .report import Report
from .uris import Record, canonicalise

IIIF_ENCODING_FORMAT = 'application/ld+json;profile="http://iiif.io/api/presentation/3/context.json"'

# Canonical URIs that are licenses or rights statements in their own right (accepted without a map entry).
_KNOWN_LICENSE = re.compile(r"^(http://creativecommons\.org/(licenses|publicdomain)/|https?://rightsstatements\.org/vocab/)")


class MediaBuilder:
    def __init__(self, source: SourceGraph, config: Config, report: Report, out: Graph) -> None:
        self.source = source
        self.config = config
        self.report = report
        self.out = out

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

    def add_media(self, record: Record) -> None:
        """One associatedMedia value: the IIIF manifest, if a template is set and the item has media."""
        template = self.config.media.iiif_manifest_template
        if not template:
            return
        if not any(isinstance(m, URIRef) for m in self.source.values(record.item.uri, O.media)):
            return
        manifest = URIRef(template.format(item_id=record.item.omeka_id, ark=record.ark))
        self.out.add((record.subject, SDO.associatedMedia, manifest))
        self.out.add((manifest, SDO.encodingFormat, Literal(IIIF_ENCODING_FORMAT)))
        self.out.add((manifest, SDO.license, self.resolve_license(record)))
