# Spec Delta

## Purpose

Defines the command-line interface of the LDS-to-SCHEMA-AP-NDE ETL tool: how it is configured, which input and output formats it supports, the run report it writes and its optional SHACL validation.

## ADDED Requirements

### Requirement: Command-line invocation
The tool SHALL run as a standalone command that takes an input dump path, an output path and a config file path. It SHALL NOT need network access or a running Omeka S instance to convert. It SHALL exit with status 0 on success and non-zero on an error.

#### Scenario: Basic conversion
- **WHEN** the user runs the command with an LDS Turtle dump, an output path and a valid config
- **THEN** a SCHEMA-AP-NDE dump is written to the output path and the exit status is 0

#### Scenario: Missing input
- **WHEN** the input file does not exist
- **THEN** the tool prints an error naming the file and exits with a non-zero status, without writing output

### Requirement: Configuration file
The tool SHALL read a YAML config file that defines at least: `default_language`, `dataset_uri`, `default_media_license`, the license map, media URL settings, and per-template field mappings (source field → target property, value shape and, for agents, default type). Missing required keys or unknown value shapes SHALL cause a clear error before any processing. A documented example config SHALL be provided.

#### Scenario: Missing dataset URI
- **WHEN** the config has no `dataset_uri` and no `--dataset-uri` flag is given
- **THEN** the tool exits with a non-zero status and an error naming `dataset_uri`

#### Scenario: Mapping change without code change
- **WHEN** the user changes a field's target property in the config
- **THEN** the next run applies the new mapping

### Requirement: Dataset URI override
A `--dataset-uri` option SHALL override the config's `dataset_uri` for that run.

#### Scenario: Override per run
- **WHEN** the config has `dataset_uri` A and the user passes `--dataset-uri` B
- **THEN** every record has `schema:isPartOf <B>`

### Requirement: Input formats
The tool SHALL accept any common RDF serialization of an LDS dump (Turtle, N-Triples, N-Quads, JSON-LD, RDF/XML), detected from the file extension or given explicitly with `--input-format`. Gzip-compressed input (`.gz`) SHALL be decompressed transparently. Source document order SHALL be preserved for the rules that depend on value order.

#### Scenario: Gzipped N-Triples
- **WHEN** the input is `dump.nt.gz`
- **THEN** it is parsed as gzip-compressed N-Triples

#### Scenario: Unknown extension
- **WHEN** the input extension is unknown and no `--input-format` is given
- **THEN** the tool exits with an error asking for `--input-format`

### Requirement: Output formats
The tool SHALL write N-Quads by default. A `--format` option SHALL also allow Turtle, N-Triples and JSON-LD. If the config sets a named graph, N-Quads output SHALL place all triples in that graph. Output SHALL be loadable into GraphDB and QLever.

#### Scenario: Default N-Quads
- **WHEN** no `--format` is given
- **THEN** the output is N-Quads

#### Scenario: Turtle on request
- **WHEN** `--format turtle` is given
- **THEN** the output is Turtle

### Requirement: Run report
Each run SHALL write a run report in CSV format, with one row per event (record or item reference, rule, detail), and print a summary of the counts per rule. The report SHALL include at least: items skipped for having no ARK, default media license applied, duplicate values dropped, unlabelled term URIs, uninterpretable dates and, when validation runs, SHACL violations.

#### Scenario: Report lists skipped item
- **WHEN** a Book item has no ARK
- **THEN** the run report has a row with that item's Omeka URI and the rule "skipped: no ARK"

#### Scenario: Clean run
- **WHEN** no fallback or lossy rule applies
- **THEN** the run report contains no event rows, and the summary shows the number of records converted

### Requirement: Optional SHACL validation
With `--validate`, the tool SHALL validate the output against a pinned copy of the SCHEMA-AP-NDE SHACL shapes shipped with the tool, record every violation in the run report and exit with a non-zero status if there are violations. The version of the shapes SHALL be recorded alongside them.

#### Scenario: Valid output
- **WHEN** the converted sample Book items are validated
- **THEN** no violations are reported and the exit status is 0

#### Scenario: Violation reported
- **WHEN** the output contains a record that violates a shape
- **THEN** the violation appears in the run report and the exit status is non-zero
