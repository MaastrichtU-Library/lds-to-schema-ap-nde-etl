# Decisions in short

The full rationale is in [`openspec/changes/archive/2026-12-09-lds-to-schema-ap-nde-etl/design.md`](openspec/changes/archive/2026-12-09-lds-to-schema-ap-nde-etl/design.md).

- **Profile-only.** Only SCHEMA-AP-NDE properties produced by the mapping are written. `publisher`,
  `inLanguage`, `bookEdition`, the WorldCat `sameAs` link and all `o:*` triples are dropped.
- **Record URIs.** `https://n2t.net/` + the first `dc:identifier` starting with `ark:/`. Items without
  an ARK are skipped and reported. Omeka API URIs are never published.
- **Language.** A source language tag is kept; otherwise `default_language` (`en`) is used.
  `inLanguage` does not influence it.
- **Duplicates.** The first `name` per language is kept, `size` values are joined with `" ; "`, and the
  first label of a term is used. Everything dropped is reported.
- **URIs in literal fields.** The Book template allows URIs in literal fields such as
  `shortDescription`. Such a value is replaced by its label (e.g. `maps`); without a label it is
  dropped and reported.
- **Term nodes.** Blank nodes with deterministic ids, a `name` from the URI's `o:label` and `sameAs`
  the canonical URI. A URI without a label gets the URI string tagged `und` as its name, and is reported.
- **Authority URIs.** Wikidata → `http://www.wikidata.org/entity/Qn`, Creative Commons →
  `http://creativecommons.org/…/` without `deed`, GeoNames → `http://www.geonames.org/{id}`. LoC, VIAF
  and STCN URIs are kept as they are.
- **Dates.** `sdDatePublished` comes from `o:modified`, or from `o:created` for items that were never
  modified (reported). `dateCreated` comes from `datePublished`; uninterpretable values are reported.
- **Media.** A record with media gets exactly one `associatedMedia`: its IIIF Presentation 3 manifest,
  with `encodingFormat` and a license. Individual Omeka media are not emitted as `ImageObject` or
  `MediaObject` nodes; the manifest already lists them. Records without media get no `associatedMedia`.
- **Licenses.** For the manifest, the item's `schema:license` is resolved: a mapped or known license URI,
  then an Omeka license item's `cc:attributionURL`, then a mapped literal. Otherwise the placeholder
  `http://rightsstatements.org/vocab/UND/1.0/` ("Copyright Undetermined") is used, and every such
  item is listed in the run report until the license policy is settled.
- **Validation.** `--validate` uses the SHACL shapes of v1.11, pinned in `shapes/` (see
  `shapes/VERSION`). SHACL warnings are reported but do not fail the run; violations do.
