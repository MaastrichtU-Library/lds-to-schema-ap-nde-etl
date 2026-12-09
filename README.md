# lds2apnde

Converts an RDF dump made by the Omeka S **Linked DataSets (LDS)** module ([this fork](https://github.com/mcoonen/Omeka-S-Module-LinkedDataSets) based on [upstream](https://github.com/netwerk-digitaal-erfgoed/Omeka-S-Module-LinkedDataSets)) into a dump that follows
the **[SCHEMA-AP-NDE](https://docs.nde.nl/schema-profile/) v1.11** generic data model of the Dutch heritage network (NDE). This first
iteration converts items made with the `Book` resource template.

The LDS dump mirrors the Omeka API: `/api/items/{id}` subjects, `o:*` housekeeping triples, untyped
literals and bare authority URIs. `lds2apnde` turns each Book item into a `schema:CreativeWork` +
`schema:Book` record with an ARK-based URI, language-tagged literals, Person/Place/DefinedTerm nodes,
identifiers, dates, dataset membership and a licensed link to the item's IIIF manifest. The output can be loaded into a triple store, such as GraphDB or
QLever. The tool works offline and does not need a running Omeka S instance.

## Table of contents

- [Install](#install)
- [Configuration](#configuration)
- [Usage](#usage)
  - [Output folder](#output-folder)
  - [CLI input arguments](#cli-input-arguments)
  - [Exit status](#exit-status)
  - [Automated tests](#automated-tests)
- [Config reference](#config-reference)
- [Decisions](#decisions)
- [Run report](#run-report)
- [Known limitations](#known-limitations)

## Install

1. Install Python 3.12 or newer.

2. Create virtual environment and activate it
```shell
python3 -m venv .venv
source .venv/bin/activate
```
3. Install the required dependencies
```shell
pip install -e ".[dev]"
```

## Configuration
The tool is configured with a YAML file that let's you control the mapping and other variables used in the conversion.
There is an example config file that needs to be copied and modified to your needs. The config file is required for the tool to run.

```shell
cp config.example.yaml config.yaml
```

Edit the resulting `config.yaml` to **set the `dataset_uri`** and review the rest of the settings. The full [config reference](#config-reference) is below.

## Usage

Run from the repository root:

```shell
# First activate the virtual environment if not already done
source .venv/bin/activate

# Then run the conversion script with:
lds2apnde /path/to/rdf/inputfile.ttl --config config.yaml --validate

# Or, when overriding the dataset URI for this run:
lds2apnde /path/to/rdf/inputfile.ttl --config config.yaml --dataset-uri https://n2t.net/ark:/<YOUR NAAN>/<ARK PID> --validate

# Example commands with sample data
# lds2apnde data/sample-data/greek-villas_v0.2-pl4.ttl --config config.yaml --dataset-uri https://n2t.net/ark:/99999/a1geAJ7 --validate
# lds2apnde data/sample-data/greek-villas_v0.2-pl4.ttl -f turtle --config config.yaml --dataset-uri https://n2t.net/ark:/99999/a1geAJ7 --validate
```

### Output folder
Each run creates a new folder `output/YYYY-MM-DD_HHMMSS/` (local start time) that holds:

- the converted dump, named after the input file plus the extension of the output format
  (`roman-villas.ttl` and `roman-villas.nt.gz` both give `roman-villas.nq`);
- `report.csv`, the run report.

Earlier runs are never overwritten; a second run in the same second gets `_2`, `_3`, …. Only
`output/.gitkeep` is committed. A summary with counts per report rule and the run folder path is
printed to stderr.

### CLI input arguments

| Argument | Meaning |
|---|---|
| `input` | LDS dump: Turtle, N-Triples, N-Quads, JSON-LD or RDF/XML, optionally gzipped (`.gz`) ar all supported |
| `-c`, `--config` | YAML config file (required) |
| `-o`, `--output-dir` | base folder for run folders (default `./output`, created if missing) |
| `-f`, `--format` | `nquads` (default), `turtle`, `ntriples` or `jsonld` |
| `--input-format` | input format when the extension does not tell (e.g. `turtle`, `ntriples`, `jsonld`) |
| `--dataset-uri` | override the config's `dataset_uri` for this run |
| `--validate` | validate the output against the pinned SHACL shapes in `shapes/` |

### Exit status

`0` success; `1` the conversion failed or `--validate` found violations (the dump and
report are still written); `2` usage error, missing input, invalid config or unreadable input. With
exit status `2` no run folder is created.

### Automated tests
The tests can be run with `pytest` in the virtual environment, from the repository root:
```shell
# First activate the virtual environment if not already done
source .venv/bin/activate

# Start the tests with:
pytest
```

## Config reference

See `config.example.yaml`, which has the full Book mapping and comments. Values are CURIEs or
absolute IRIs; built-in prefixes are `schema` (`https://schema.org/`), `o`, `dc`/`dcterms`
(`http://purl.org/dc/terms/`), `bibo`, `cc`, `rdf` and `xsd`. Add more under `prefixes:`.

| Key | Required | Meaning |
|---|---|---|
| `default_language` | yes | language tag for literals that have none |
| `dataset_uri` | yes (or `--dataset-uri`) | n2t URI of the LDS dataset item's ARK; every record is `schema:isPartOf` it |
| `default_media_license` | yes | license for the IIIF manifest when the item license cannot be resolved |
| `ark_resolver` | no | prefix for record URIs (default `https://n2t.net/`) |
| `license_map` | no | item license value (canonical IRI or literal) → license URI |
| `media.iiif_manifest_template` | no | IIIF manifest URL, the record's only `associatedMedia`; placeholders `{item_id}`, `{ark}`. Without it no record gets `associatedMedia` |
| `named_graph` | no | graph IRI for all triples (N-Quads only) |
| `templates.<label>.types` | yes | record classes, e.g. `[schema:CreativeWork, schema:Book]` |
| `templates.<label>.fields` | yes | `source: {to: target, as: shape}`; `type` for agents, `property_id` for `property_value` |

Items are selected by the `o:label` of their resource template. Value shapes:

| Shape | Output |
|---|---|
| `lang_literal` | every value, language-tagged |
| `first_lang_literal` | the first value per language; others are reported |
| `joined_lang_literal` | all values per language joined with `" ; "` |
| `agent` | creator node, typed with `type` or untyped, `name` and `sameAs` |
| `place` | `schema:Place` node with `name` and `sameAs` |
| `defined_term` | `schema:DefinedTerm` node with `name` and `sameAs` |
| `property_value` | `schema:PropertyValue` with `propertyID` and `value`; URI values are dropped |
| `date` | at most one date: `xsd:gYear`, `xsd:gYearMonth`, `xsd:date` or `edtf:EDTF` |

Built in, not configured: the ARK (`schema:identifier` and the record URI), `sdDatePublished` (from
`o:modified`) and `associatedMedia` (the IIIF manifest, for items with `o:media`).

## Decisions

The main mapping and design decisions are summarised in [DECISIONS.md](DECISIONS.md).

## Run report

`report.csv` has the columns `item`, `omeka_id`, `rule` and `detail`, one row per event:

| Rule | When |
|---|---|
| `skipped: no ARK` | a selected item has no `dc:identifier` starting with `ark:/` |
| `dropped: duplicate value` | a second value of a `first_lang_literal` field (e.g. a second title) |
| `dropped: duplicate term label` | a term URI has more than one label in a language |
| `dropped: URI value without label` | a URI in a literal field has no label |
| `fallback: unlabelled term URI` | a term node's name falls back to its URI |
| `fallback: default media license` | an item's IIIF manifest gets `default_media_license` |
| `fallback: sdDatePublished from o:created` | the item has no `o:modified` |
| `missing: no o:modified or o:created` | the record gets no `sdDatePublished` |
| `dropped: uninterpretable date` / `dropped: extra date` | a `datePublished` value is not used |
| `shacl: violation` / `shacl: warning` | a SHACL result from `--validate` |
| `error` | the conversion failed; the message is in `detail` |

## Known limitations

- **`roman-villas.ttl` predates the LDS fixes.** This production sample has merged blank nodes, which
  do not affect the output because individual media are not emitted. It also holds Book items that are
  not part of the dataset, and those do become records: the tool converts every Book item in the dump.
  Use dumps made with the fixed module (version 0.2-pl4 and later), like `greek-villas_v0.2-pl4.ttl` (`greek-villas_v0.2-pl2.ttl` is
  the same dev-stack data dumped with the old module).
- **No direct thumbnail.** Portals have to read the IIIF manifest to show an image. A `MediaObject`
  for the item's primary media could be added later if needed (design D8).
- **Titles in Latin or Dutch come out as `@en`.** Omeka values have no language tags yet. Once they
  are tagged in Omeka, the tool picks the tags up automatically.
- **Creator typing is a per-field default.** A corporate author is typed `schema:Person`; printers and
  contributors are untyped.
- **Book only.** Other resource templates need their own entry under `templates`.
