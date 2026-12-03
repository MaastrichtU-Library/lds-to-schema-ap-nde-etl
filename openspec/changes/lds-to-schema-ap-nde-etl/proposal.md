# Proposal

## Why

The Linked DataSets (LDS) module exports Omeka S datasets as RDF dumps that mirror the Omeka API: internal `/api/items/{id}` subject URIs, `o:*` housekeeping triples, untyped literals and bare authority URIs. The Dutch heritage network (NDE) expects data in the SCHEMA-AP-NDE generic data model (v1.11). Without a conversion, our datasets cannot be discovered or combined by NDE service platforms. This first iteration covers items created with the `Book` resource template.

## What Changes

- New standalone command-line ETL tool at the root of this repository (`lds-to-schema-ap-nde-etl`; Python, rdflib). It reads an LDS dump (Turtle, N-Triples, JSON-LD, RDF/XML, optionally gzipped) and writes a SCHEMA-AP-NDE compliant dump (N-Quads by default) that can be loaded into GraphDB or QLever.
- Output is **profile-only**: only properties defined by SCHEMA-AP-NDE are emitted. A future iteration may switch to "combined, with an explicit drop-list" (§3.2.2 of the standard).
- Authority URIs are canonicalised to the form the NDE Network of Terms uses (Wikidata entity URIs, `http://creativecommons.org/…/` licenses, `http://www.geonames.org/{id}`).
- Item subjects are rewritten from `/api/items/{id}` to `https://n2t.net/` + the item's ARK (`dc:identifier` matching `^ark:/`). Items without an ARK are skipped.
- A YAML config file controls the default language, the dataset URI, template selection, field-to-property mapping, creator typing, license lookup, the default license and the IIIF manifest URL template.
- Every Book item is reshaped into a `schema:CreativeWork` + `schema:Book` record with language-tagged literals, Person/Organization/Place/DefinedTerm nodes, `PropertyValue` identifiers, `sdDatePublished`, `isPartOf` the dataset, and one `associatedMedia` link to the item's IIIF manifest, with its license. Individual Omeka media are not emitted as separate media objects; the manifest already lists them.
- A run report lists every fallback or lossy rule that was applied: skipped items, default licenses, dropped duplicate values and unresolved labels.
- Each run writes its results into a new timestamped subfolder of an `output/` folder at the repository root (for example `output/2026-12-01_143005/`), which holds both the converted dump and the run report. Earlier runs are never overwritten. The run folders are gitignored.
- Optional SHACL validation against a vendored, pinned copy of the NDE SHACL shapes.
- No changes to the LDS module or to the Omeka S stack.

## Capabilities

### New Capabilities
- `ap-nde-etl/conversion`: transformation rules from an LDS dump to SCHEMA-AP-NDE: item selection, URI rewriting, field mapping, language tagging, duplicate handling, term nodes, URI canonicalisation, identifiers, dates, dataset membership, media and licenses.
- `ap-nde-etl/cli`: the command-line interface, config file, input/output formats, the per-run output folder, run report and optional SHACL validation.

### Modified Capabilities
<!-- none -->

## Impact

- New code: the root of this repository (`lds-to-schema-ap-nde-etl`, its own git repository, which also holds this OpenSpec change). Python ≥ 3.12 with `rdflib`, `pyyaml`, `pyshacl` and `pytest` in a venv. No dependency on the running Docker stack.
- Inputs: LDS dumps produced by the `Omeka-S-Module-LinkedDataSets` module (a separate repository). The sample `data/sample-data/roman-villas.ttl` predates the blank-node fix (`c417421`), so its media thumbnail data is unusable. This no longer affects the output, because individual media are not emitted, but the sample should still be regenerated with the fixed module.
- Reference: `Book.json` from the `omekas-resource-templates` repository, `data/docs/SCHEMA-AP-NDE standard v1.11.html`.
- Data quality follow-ups outside this change: language tags on Omeka values, merging multiple `name` values, and the license policy (placeholder UND).
