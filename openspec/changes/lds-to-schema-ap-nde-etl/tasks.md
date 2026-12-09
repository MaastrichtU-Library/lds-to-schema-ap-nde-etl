# Tasks

## 1. Project scaffolding

- [x] 1.1 Create `pyproject.toml` (Python ≥ 3.12; `rdflib`, `pyyaml`, `pyshacl`; dev: `pytest`) and the `src/lds2apnde/` package with a `lds2apnde` console entry point. Verify that `pip install -e .[dev]` in a venv succeeds and `lds2apnde --help` prints usage
- [x] 1.2 Create the `output/` folder at the repository root with an empty `.gitkeep`, and add `output/*` and `!output/.gitkeep` to `.gitignore` (D17). Verify with `git status` that `output/.gitkeep` shows as untracked and that a dummy file in `output/test-run/` is ignored, then remove the dummy file
- [x] 1.3 Cut test fixtures from `data/sample-data/roman-villas.ttl` into `tests/fixtures/`: items 6343 and 101000 with their labels, a few of their media, the Book resource template, license item 2214, plus a synthetic item with no ARK, one with a literal author and isbn, and one with `@nl`-tagged values. Verify the fixtures parse with rdflib

## 2. Config and loading

- [x] 2.1 Implement config loading and validation (required keys, known value shapes, per-template field map, `--dataset-uri` override) and write `config.example.yaml` covering the full Book mapping (D11). Verify with unit tests for a valid config, a missing `dataset_uri`, an unknown shape and the override
- [x] 2.2 Implement input loading: format detection by extension or `--input-format`, transparent `.gz`, and a document-order index of triples (D3b). Verify with unit tests that the order of item 101000's names and shortDescriptions matches the file, for `.ttl`, `.nt` and `.nt.gz`
- [x] 2.3 Implement item selection by resource-template label (D12). Verify with a unit test that only the Book items are selected from the fixture, not `cc:License` or item sets

## 3. Identity and URIs

- [x] 3.1 Implement ARK subject rewriting: the first `dc:identifier` matching `^ark:/` → `https://n2t.net/…`, a URI map for all selected items, and skipping plus reporting of items without an ARK (D10). Verify with unit tests for item 6343, the no-ARK item and an item with mixed identifiers
- [x] 3.2 Implement authority URI canonicalisation (Wikidata wiki/entity → `http://www.wikidata.org/entity/`, CC https/deed → canonical `http://`, GeoNames sws/https/suffixed forms → `http://www.geonames.org/{id}`, LoC/VIAF/STCN unchanged) (D6). Verify with table-driven unit tests from the spec scenarios

## 4. Value shapers

- [x] 4.1 Implement language tagging (keep the source tag, else `default_language`) and the duplicate rules: first name, `" ; "` join for size, first term label (D2, D3). Verify with unit tests: Mercator name → `@en`, `@nl` preserved, item 101000 name and size
- [x] 4.2 Implement term nodes: agent (Person, Organization or untyped per config), Place and DefinedTerm, with `sameAs`, label lookup, the unlabelled-URI fallback (`und` + report) and deterministic blank-node ids (D5, D11). Verify with unit tests for Mercator (Person), the manufacturer (untyped), the literal author, the Amsterdam Place and an unlabelled genre, and that two runs give identical node ids
- [x] 4.3 Implement identifier shapes (ARK string, ISBN and call-number `PropertyValue`, dropping `itemLocation` URIs) and dates (`sdDatePublished` from `o:modified`; `dateCreated` from `datePublished` with gYear/gYearMonth/date typing, EDTF for intervals and uncertain values, report on uninterpretable values). Verify with unit tests from the spec scenarios

## 5. Media and licenses

- [x] 5.1 Implement the license resolution chain (canonicalise → `license_map` → `cc:attributionURL` of an Omeka license item → literal lookup → `default_media_license` + report) (D8, D9). Verify with unit tests for the Wikidata wiki URI, item 2214, `"CC-BY"` and no license (→ UND)
- [x] 5.2 Implement `associatedMedia` nodes (ImageObject/MediaObject typing by media type, `contentUrl` from `o:original_url`, `thumbnailUrl` from the config template or from `o:thumbnail_urls` when enabled) and the IIIF manifest entry with its encodingFormat. Verify with unit tests on item 6343's media. Check the thumbnail and IIIF URL templates in `config.example.yaml` against the live site and note the result in the README

## 6. Record assembly, output and report

- [x] 6.1 Assemble records per the D11 mapping (types `CreativeWork` + `Book`, `isPartOf` dataset, `<dataset> a schema:Dataset`, everything else dropped), driven by the config. Verify with a unit test that item 6343's output contains exactly the expected predicates and no `o:*`, `publisher` or literal `isPartOf`
- [x] 6.2 Implement output serialization (N-Quads by default, `--format turtle|ntriples|jsonld`, optional named graph) and the CLI wiring (input, config, `--output-dir`, exit codes, missing-input error). Verify with CLI tests via `pytest` that each format is produced and that two runs give two run folders with byte-identical N-Quads
- [x] 6.3 Implement the per-run output folder (D17): base folder `./output` or `--output-dir`, created if missing; run folder `YYYY-MM-DD_HHMMSS` from the local start time with `_2`, `_3`, … on collision; dump named `<input stem>.<format ext>`; run folder created only after input and config checks pass; its path printed in the stderr summary. Verify with `pytest` tests that use `tmp_path` as `--output-dir` and a frozen clock: the folder name and file names, the `.nt.gz` → `.ttl` naming, the same-second collision, the created base folder, and no folder on a config error
- [x] 6.4 Implement the CSV run report (`report.csv` in the run folder, also written when validation fails) and the stderr summary, covering every rule listed in the CLI spec. Verify with a test that converting the fixture produces the expected report rows in the run folder (no-ARK skip, dropped name, default license)

## 7. Validation

- [x] 7.1 Vendor the SCHEMA-AP-NDE SHACL shapes matching v1.11 into `shapes/` with a `VERSION` file (source URL and commit), and implement `--validate` with `pyshacl`, violations in the run folder's report and a non-zero exit. Verify with a test that a deliberately broken record (no name) fails, with the dump and report still in its run folder, and that the fixture output passes

## 8. Documentation and integration

- [x] 8.1 Write `README.md`: purpose, install, usage (run from the repository root; results land in `output/<timestamp>/`), config reference, the decision summary (profile-only, language rule, duplicate rules, license placeholder) and the known limitations (blank-node-corrupted sample, `@en` titles). Verify that the documented commands run as written
- [x] 8.2 End-to-end check: convert the full `roman-villas.ttl` with `--validate` and a real `dataset_uri`, confirm that a new run folder under `output/` holds the dump and `report.csv`, with the 5 Book records, zero SHACL violations and an understandable run report, and load the N-Quads from that folder into a scratch repository in the developer's GraphDB or QLever. This last step is done by the developer, since Claude does not start services
- [x] 8.3 Ask the developer to regenerate the sample dump with the fixed LDS module, rerun 8.2 on it, and confirm the output still has one manifest per Book with media. The production dump `roman-villas.ttl` cannot be regenerated, and the LDS fix moved from `c417421` to the archived LDS changes `fix-blank-node-collision` and `fix-crawler-link-scope`. Instead the developer made representative items in the dev stack and dumped them with the old module (`data/sample-data/greek-villas_v0.2-pl2.ttl`) and the fixed module (`greek-villas_v0.2-pl4.ttl`); 8.2 was rerun on both

## 9. Manifest-only associatedMedia (D8, revised 2026-12-01)

- [x] 9.1 Remove the per-media `associatedMedia` nodes from `media.py`: emit only the IIIF manifest entry with its encodingFormat and license, resolve the license (and report the default) only when a manifest is emitted, and remove the thumbnail code. Remove `thumbnail_url_template`, `use_dump_thumbnail_urls` and `dump_thumbnail_size` from `config.py` and `config.example.yaml`. Verify with updated unit tests in `test_media.py`, `test_convert.py` and `test_config.py`: item 6343 has exactly one associatedMedia (its manifest), the output has no ImageObject, MediaObject, contentUrl, thumbnailUrl or associatedMedia blank nodes, an item without media gets no associatedMedia and no license event, a config without `iiif_manifest_template` gives no associatedMedia, and the license chain tests still pass
- [x] 9.2 Update `README.md` for the manifest-only output: the decision summary, config reference, media URL templates (keep the IIIF check, drop the thumbnail rows) and known limitations (drop the `o:thumbnail_urls` item). Rerun the full `roman-villas.ttl` with `--validate` and confirm that each of the 5 records has exactly one associatedMedia, the manifest, with zero SHACL violations
