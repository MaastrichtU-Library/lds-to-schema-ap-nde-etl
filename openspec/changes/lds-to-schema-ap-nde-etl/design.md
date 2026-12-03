# Design

## Context

See proposal.md (Why) for motivation. The current state that shapes the approach:

- **The LDS dump is the Omeka API flattened to RDF.** `ItemSetCrawler` fetches the JSON-LD of every item in the dataset's item sets, converts each to N-Triples with EasyRdf and merges them (`DataDumpJob::mergeTriples`). As a result, the dump contains Items, Media, ItemSets, ResourceTemplates, Properties, Vocabularies, Sites and Users, all with `o:*` housekeeping triples. `roman-villas.ttl` has 6 Items (5 Books), 994 Media and 60 ItemSets.
- **The Book template is already mostly schema.org.** 29 of its 30 fields use `https://schema.org/`. The exception is `bibo:shortDescription`. The work is mostly reshaping values, not renaming predicates.
- **Values come with their labels.** Value-suggest values are bare URIs, with their label written as a separate triple, for example `<http://www.wikidata.org/entity/Q6353> o:label "Gerard Mercator"^^xsd:string`. No network lookups are needed to name Person, Place or DefinedTerm nodes.
- **Literals have no language tag.** Every literal is `xsd:string` (or `xsd:gYear` and the like). Some items outside the sample do carry `@lang` tags.
- **ARKs come from the Ark module, not the template.** Each item has `dc:identifier "ark:/27364/…"`, even though Book.json has no identifier field.
- **The LDS dataset is itself an Omeka item.** It has `schema:isBasedOn` → item sets and is **not** part of the dump.
- **Licenses are heterogeneous.** The sample contains Wikidata `/wiki/` URIs, Wikidata `/entity/` URIs, links to an Omeka `cc:License` item (`/api/items/2214` with `cc:attributionURL`), the literal `"CC-BY"`, and Books with no license.
- **The sample dump predates the blank-node fix.** In `roman-villas.ttl` all 994 media point to the same `_:genid1`, which is also a merged resource-template property row. The LDS module has since been fixed in `c417421` (it prefixes blank-node IDs with md5(uri)), but `o:thumbnail_urls` cannot be recovered from this sample.
- **The target is SCHEMA-AP-NDE v1.11**, a living standard (v2.0 is planned). Its normative form is the SHACL shapes published on GitHub, from which the HTML specification is generated.

## Goals / Non-Goals

**Goals:**
- A deterministic, offline, config-driven conversion of Book items in an LDS dump into records that validate against the SCHEMA-AP-NDE SHACL shapes.
- Mapping changes, such as adding a field or changing a target property, should mostly need config edits rather than code edits.
- Every lossy or fallback decision is visible in a run report.

**Non-Goals:**
- Other resource templates than Book (later iterations; the config is keyed per template so they can be added).
- The "combined" publication method (generic plus domain model in one dump).
- Online enrichment (Wikidata or VIAF lookups to type creators or fetch multilingual labels).
- Serving resolvable per-resource URIs or content negotiation. This tool produces dumps only; ARK resolution via n2t.net exists already.
- Changing the LDS module or the Omeka data. Data-quality fixes happen in Omeka by others.
- Describing the dataset itself (DCAT or `schema:Dataset` metadata beyond its type). That is the LDS module's data catalog.

## Decisions

The decisions were taken in the exploration session on 2026-11-30 and are numbered here for reference.

### D1. Profile-only output
Only properties defined by SCHEMA-AP-NDE (and the node shapes they need) are emitted. Unmapped fields are dropped.
- *Alternative:* "combined, with an explicit drop-list" (§3.2.2): reshape the mapped fields, pass the remaining schema.org triples through, and drop `o:*`, the literal `isPartOf`, and so on. It keeps publisher, edition and language at no cost and is allowed by the standard. **Deferred to a future iteration.** The config shape (a per-template field map) is chosen so that a `passthrough` or drop-list section can be added later without restructuring.

### D2. Language tagging
1. A source literal that already has a language tag keeps it.
2. Otherwise it is tagged with the config `default_language` (`en`; UM writes its metadata in English).

This applies to every literal the profile requires to be language-tagged: `name`, `description`, `abstract`, `size`, and the `name` of Person, Organization, Place and DefinedTerm nodes. `inLanguage` is **not** used: it describes the book, not the metadata.
- *Alternatives:* derive the tag from `inLanguage` (rejected: wrong semantics); `und` for term labels (rejected for simplicity and consistency).
- *Known trade-off:* Latin or Dutch titles come out as `@en`. The language tags will be corrected later in Omeka; rule 1 then picks them up automatically.

### D3. Duplicate values within one language (hard rules, not configurable)
- `name` (the work): take the **first** value only. Others go into the run report. The multiple values will later be merged in Omeka into one, separated by `:`.
- `size`: **join** all values with `" ; "` in source order, which recreates the ISBD physical description (e.g. `"498 p. ; in-8"`).
- Term labels (Person, Organization, Place and DefinedTerm `name` from `o:label`): take the **first** label (e.g. "Amsterdam" rather than "Amsterodami").

### D3b. "First" means document order
rdflib's `Graph` is an unordered set, so its iteration order is not a contract. The ETL records the **document order** of triples while parsing (an ordered side index fed by the parser) and uses it for "first" and for join order. EasyRdf writes values in Omeka's value order, so document order reflects the order in Omeka.
- *Alternative:* rely on the insertion order of rdflib's Memory store (rejected: an implementation detail).

### D4. Creator roles
`author`, `illustrator`, `editor`, `translator`, `manufacturer` (printer) and `contributor` all map to flat `schema:creator` values, without `Role` nodes (§4.2.7). The list lives in config. `publisher` is not a production role and is dropped (D1).

### D5. Creator typing by per-field defaults
The config sets a default type per source field: `author`, `illustrator`, `editor` and `translator` → `schema:Person`. For `manufacturer` and `contributor` the type is **omitted**, which §4.2.7 allows when the kind is unknown; a name is still required. Printers are often firms.
- *Alternatives:* look up Wikidata P31 or the VIAF record type (rejected for now: needs the network, is slow and non-deterministic; possible later enrichment step); omit all types (rejected: loses information).

### D6. Authority URI canonicalisation
Use the URI form each vocabulary publishes as its identifier, because IRIs are compared as exact strings and `sameAs` matching (§3.7) depends on it.
- Wikidata: `https://www.wikidata.org/wiki/Qn`, `https://www.wikidata.org/entity/Qn` → `http://www.wikidata.org/entity/Qn` (Wikidata's concept URI; matches what the NDE value-suggest pickers already store).
- Creative Commons: `https://creativecommons.org/licenses/…` → `http://creativecommons.org/licenses/…/`, with `deed.xx` and similar suffixes stripped (§4.7.1).
- GeoNames: `http(s)://sws.geonames.org/{id}/` and `https://www.geonames.org/{id}` (with or without a trailing slash or `/{name}.html` suffix) → `http://www.geonames.org/{id}`. This is the form the NDE Network of Terms uses, even though GeoNames' own RDF identifier is `https://sws.geonames.org/{id}/`. The sample dump mixes both forms for the same place (`12500996`), so without this rule `sameAs` links would not match.
- LoC, VIAF and STCN: **left as stored**.

The https requirement of §3.4 applies to the schema.org namespace only. The output always uses `https://schema.org/`.

### D7. Dataset membership
The config key `dataset_uri` (required) holds the n2t URI of the **LDS dataset item's ARK**. A `--dataset-uri` CLI flag overrides it per run. The output contains `<dataset_uri> a schema:Dataset`, and every record gets `schema:isPartOf <dataset_uri>`. Item sets are not used, because they are Omeka groupings and not published datasets. The dataset cannot be derived from the dump, because the dump does not reference the dataset item.

### D8. Media: the IIIF manifest only, and license resolution
*Revised 2026-12-01.* A record gets **one** `associatedMedia` value: the item's IIIF Presentation 3 manifest. Individual Omeka media (`o:media`) are **not** emitted as `ImageObject`/`MediaObject` nodes. The manifest already lists every image in order, with its own thumbnails, so per-media nodes only repeat that. They made up about 98% of the output (6,097 triples for the 5 sample Books, 133 without them), and their `thumbnailUrl` depended on a URL template, because `o:thumbnail_urls` in the sample is corrupt.

The manifest entry is emitted when the item has at least one `o:media` and the config sets `iiif_manifest_template` (e.g. `{base}/iiif/3/{item_id}/manifest`). It has the manifest IRI as subject, `encodingFormat "application/ld+json;profile=\"http://iiif.io/api/presentation/3/context.json\""` and one `license` (§4.2.6). An item without media, or a run without `iiif_manifest_template`, gives a record without `associatedMedia`. That is valid under v1.11 but may not be under v2.0 (see Risks).

The manifest `license` is resolved from the **item's** `schema:license`, first match wins:
  1. an IRI → canonicalise (D6) → config `license_map` lookup (e.g. `http://www.wikidata.org/entity/Q20007257` → `http://creativecommons.org/licenses/by/4.0/`);
  2. an IRI of an Omeka `cc:License` item in the dump → its `cc:attributionURL` → canonicalise;
  3. a literal → config `license_map` lookup by string (e.g. `"CC-BY"`);
  4. nothing resolved → config `default_media_license` (D9).

The license is resolved, and a default-license event reported, only for records that get a manifest entry.

The config keys `thumbnail_url_template`, `use_dump_thumbnail_urls` and `dump_thumbnail_size` are removed. Like any other unknown config key, they are ignored if an old config still has them.

- *Alternatives:* one node per Omeka media item, plus the manifest (rejected: the first implementation did this; it is bulky, repeats the manifest and depends on a thumbnail URL template); the manifest plus one `MediaObject` for `o:primary_media`, to give portals a direct thumbnail (rejected for now: needs the thumbnail template again; can be added later if NDE portals need it).

### D9. Default media license placeholder and run report
`default_media_license` is `http://rightsstatements.org/vocab/UND/1.0/` (Copyright Undetermined). It is a valid, canonical rights statement that honestly says "decision pending" while the internal license discussions are ongoing. The items it was applied to are not found through a marker URI but through the **run report**.
- *Alternative:* a self-minted marker URI (rejected: it doesn't resolve, means nothing to consumers, and might fail validation).

The run report is a CSV (one row per event: item URI, Omeka id, rule, detail) plus a summary on stderr. It records: items skipped for having no ARK, default license applied, duplicate `name` values dropped, term labels dropped, URIs without a label (so the node name falls back, see the conversion spec), unparseable dates, and SHACL violations when `--validate` is used.

### D10. Subject URIs from ARKs
The subject becomes `https://n2t.net/` + the **first** `dc:identifier` in document order matching `^ark:/`. The ARK string is also emitted as `schema:identifier`. Items without an ARK are **skipped** and listed in the run report. A non-persistent API URI must never be published (§4.2.2), and blank nodes are forbidden. The rewrite is applied wherever the item IRI occurs, including as an object. Under profile-only no mapped Book property points to another Omeka item, but the URI map is built up front so that later iterations get this for free.

### D11. Book.json field mapping

| Book field | → AP-NDE | Value shape |
|---|---|---|
| `schema:name` | `name` | lang literal, first value (D3) |
| `schema:description` | `description` | lang literal |
| `schema:abstract` | `abstract` | lang literal |
| `bibo:shortDescription` | `size` | lang literal, values joined with ` ; ` (D3) |
| `schema:author`, `illustrator`, `editor`, `translator`, `manufacturer`, `contributor` | `creator` | Person, Organization or untyped node (D4, D5) |
| `schema:datePublished` | `dateCreated` | keep `xsd:gYear`, `xsd:gYearMonth` or `xsd:date`; a plain `YYYY` string → `xsd:gYear`; an interval or uncertain value → `edtf:EDTF`; at most one value |
| `schema:locationCreated` | `locationCreated` | Place |
| `schema:contentLocation` | `contentLocation` | Place |
| `schema:keywords` | `about` | DefinedTerm |
| `schema:genre` | `genre` | DefinedTerm |
| `schema:isbn` | `identifier` | `PropertyValue` (`propertyID "ISBN"`) |
| `schema:itemLocation` (literal part) | `identifier` | `PropertyValue` (`propertyID "call number"`); IRI values (the holding library in GeoNames) are dropped |
| `dc:identifier` (ARK) | `identifier` + subject URI | plain string (D10) |
| `o:modified` | `sdDatePublished` | `xsd:dateTime` |
| `o:media` | `associatedMedia` | the IIIF manifest only, if the item has media (D8) |
| *(class)* | `a schema:CreativeWork, schema:Book` | §4.2.1 requires the explicit superclass |

The following are dropped: `publisher`, `inLanguage`, `bookEdition`, `partOfSeries`, `volumeNumber`, `copyrightYear`, `copyrightHolder`, `provider`, `conditionsOfAccess`, `sameAs`, `relatedLink`, `isPartOf` (literal), and `license` (used only for media). All other `o:*` and `dc:*` triples are dropped too.

**Term node construction** (Person, Organization, Place, DefinedTerm), following §3.7:
- source value is an IRI → a blank node with type, `name` from the first `o:label` (D3, language per D2), and `sameAs <canonical IRI>` (D6);
- source value is a literal → a blank node with type and `name` only;
- an IRI without any label → the node still gets `sameAs`, and its `name` falls back to the IRI string tagged `und`. This is logged in the report. `name` is required, so this fallback keeps the record valid while making the gap visible.

Blank nodes are used for term nodes because §3.7 states that the referencing node is local to the dataset. Their labels are made deterministic (hashed from the record URI, property and value) so repeated runs produce identical output.

### D12. Item selection
Selected items are those whose `o:resource_template` IRI has an `o:label` equal to a template key in the config (`Book`). `o:Media`, `cc:License` items and labels are read only for lookups. Everything else is ignored.
- *Alternative:* select by `rdf:type schema:Book` (rejected: other templates may reuse the class).

### D13. Output format
N-Quads by default (§3.3 recommends it for dumps). `--format` also accepts `turtle`, `ntriples` and `jsonld`. Triples go into the default graph unless the config sets `named_graph`, which only N-Quads and TriG can express.

### D14. Input
Any format rdflib parses, detected from the file extension or given with `--input-format`. `.gz` input is decompressed transparently, since LDS can produce gzipped dumps. The whole dump is loaded into memory. Current dumps are about 1 MB, so this is fine (see Risks).

### D15. Validation
`--validate` runs `pyshacl` on the output against a **vendored, pinned** copy of the NDE SHACL shapes (stored under the project, with their version or commit recorded). Violations go into the run report, and the exit code is non-zero when there are any. The shapes are pinned because the standard changes often (v1.11 now, v2.0 planned), and an upgrade should be a deliberate step.

### D16. Stack and layout
Python ≥ 3.12, `rdflib`, `pyyaml`, `pyshacl`; `pytest` for tests; packaged with `pyproject.toml`, with a console entry point (e.g. `lds2apnde`). Suggested layout:

```
./                 (repository root)
  pyproject.toml   README.md   config.example.yaml
  src/lds2apnde/   cli.py  config.py  load.py (ordered parse)  select.py
                   uris.py (ARK + canonicalise)  shapers.py (lang, terms, dates, identifiers)
                   media.py (license chain, IIIF)  emit.py  report.py  validate.py
  shapes/          vendored SHACL shapes + VERSION
  tests/           fixtures cut from roman-villas.ttl (items 6343, 101000) + unit tests
  data/            existing docs and sample data
  output/          one timestamped subfolder per run (D17); only .gitkeep is committed
  openspec/        this change and the specs
```

- *Alternatives:* SPARQL CONSTRUCT files as the mapping (rejected: language tagging, license chains and fallbacks become complicated SPARQL, and "config" turns into editing queries); RML/YARRRML (rejected: built for non-RDF sources, and adds tooling).

The per-field value shapes (`lang_literal`, `first_lang_literal`, `joined_lang_literal`, `agent`, `place`, `defined_term`, `property_value`, `date`) are implemented in code. The config selects them by name per field.

### D17. Per-run output folders
The tool does not take an output file path. Every run creates a new subfolder of a base output folder and writes all its files there:

```
output/
  .gitkeep
  2026-12-01_143005/
    roman-villas.nq      the converted dump
    report.csv           the run report
```

- **Base folder:** `output/` at the repository root, created by this change with a committed `.gitkeep`. The tool resolves it as `./output` relative to the current working directory (the README says to run from the repository root) and creates it if it is missing. `--output-dir <path>` uses a different base folder.
- **Run folder name:** the local start time of the run as `YYYY-MM-DD_HHMMSS`. It sorts chronologically and has no colons, so it works on every file system. If that folder already exists (two runs in the same second), `_2`, `_3`, … is appended. Existing run folders are never overwritten or deleted.
- **File names:** the dump is named after the input file, with compression and RDF extensions stripped, plus the extension of the output format (`.nq`, `.ttl`, `.nt`, `.jsonld`). So `roman-villas.ttl` and `roman-villas.nt.gz` both give `roman-villas.nq`. The report is always `report.csv`.
- **When the folder is created:** only after the input file exists and the config validates. Errors found before that (missing input, bad config, unknown input format) leave no empty run folder behind. Once a run folder exists, the report is always written into it, also when `--validate` finds violations or the conversion fails partway, so every run folder explains itself.
- **Feedback:** the stderr summary ends with the path of the run folder.
- **Git:** `.gitignore` gets `output/*` and `!output/.gitkeep`, so the folder exists in a fresh clone but run results are never committed.
- *Alternatives:* an output file path argument (rejected: easy to overwrite an earlier result, and the report needs a second path); a single fixed `output/` folder that is overwritten (rejected: loses the history of runs that you may want to compare); UTC or ISO 8601 with colons (rejected: colons break on some file systems, and local time is what the developer expects to see).

### Config sketch (illustrative)

```yaml
default_language: en
dataset_uri: https://n2t.net/ark:/27364/XXXXXXX
ark_resolver: https://n2t.net/
default_media_license: http://rightsstatements.org/vocab/UND/1.0/
license_map:
  http://www.wikidata.org/entity/Q20007257: http://creativecommons.org/licenses/by/4.0/
  "CC-BY": http://creativecommons.org/licenses/by/4.0/
media:
  iiif_manifest_template: https://digitalcollections.library.maastrichtuniversity.nl/iiif/3/{item_id}/manifest
templates:
  Book:
    types: [schema:CreativeWork, schema:Book]
    fields:
      schema:name:               {to: schema:name, as: first_lang_literal}
      bibo:shortDescription:     {to: schema:size, as: joined_lang_literal}
      schema:author:             {to: schema:creator, as: agent, type: schema:Person}
      schema:manufacturer:       {to: schema:creator, as: agent}
      schema:locationCreated:    {to: schema:locationCreated, as: place}
      schema:isbn:               {to: schema:identifier, as: property_value, property_id: ISBN}
      # ...
```

The IIIF manifest URL template was checked against the live IIIF Server during implementation (see README).

## Risks / Trade-offs

- [Sample dump is corrupt for media (shared `_:genid1`)] → No longer affects the output, since per-media nodes are not emitted (D8). Regenerate the sample with the fixed LDS module (`c417421`) before final acceptance anyway.
- [Language tags are wrong for non-English titles (`@en`)] → Accepted for now (D2). The fix happens in Omeka, and the ETL respects existing tags.
- [Information loss from profile-only (publisher, edition, WorldCat link…)] → Accepted for iteration 1. Combined mode is deferred (D1), and the config is structured to allow it.
- [Dropped duplicate names] → Logged in the run report. The names will be merged in Omeka later.
- [UND license placeholder published to NDE] → It is an honest statement, every affected item is listed in the run report, and it gets replaced once the license policy is settled.
- [Living standard drifts (v2.0: required associatedMedia, stricter dates and sizes)] → Vendored, pinned SHACL shapes. Upgrading means bumping the shapes and rerunning `--validate`. If v2.0 requires a `MediaObject` with `contentUrl`/`thumbnailUrl` next to the manifest, revisit D8 (the primary-media alternative).
- [Portals want a thumbnail without parsing the manifest] → Accepted for now. The manifest is valid `associatedMedia` under v1.11 (checked with `--validate`); a primary-media node can be added later (D8).
- [Creator typing heuristics are wrong for some agents (e.g. a corporate author)] → An untyped node is always valid, and the per-field defaults can be changed in config. Online typing can be added as a later enrichment.
- [In-memory processing does not scale to very large dumps] → Fine at the current size (about 1 MB). If dumps grow to millions of triples, processing can be streamed per item, since LDS already emits per-item chunks.
- [The IIIF manifest URL template doesn't match the live server] → Verified against the live site during implementation. It is a config value, so it's easy to fix.
- [Document-order capture depends on parser behaviour] → A unit test on item 101000 checks first-name selection and size join order.

## Migration Plan

None needed. This is a new, standalone tool with no deployed predecessor. Rollout means producing an LDS dump, running the ETL with a reviewed config, checking the run report and `--validate` output in the new run folder under `output/`, then loading the dump from that folder into GraphDB or QLever. Rollback means not publishing the output.

## Open Questions

- The value of `dataset_uri` for the first real run (the ARK of the LDS dataset item).
