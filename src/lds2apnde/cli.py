"""Command-line interface (CLI spec; design D13, D14, D15, D17)."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import report as r
from .config import ConfigError, load_config
from .convert import convert
from .emit import DEFAULT_FORMAT, OUTPUT_FORMATS, REPORT_NAME, create_run_folder, serialize
from .load import INPUT_FORMAT_ALIASES, InputError, detect_format, load, strip_extensions
from .report import Report

EXIT_OK = 0
EXIT_FAILED = 1  # conversion failed, or --validate found violations
EXIT_USAGE = 2  # bad arguments, missing input, invalid config, unknown input format


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lds2apnde",
        description=(
            "Convert an Omeka S Linked DataSets (LDS) dump into a SCHEMA-AP-NDE dump. "
            "Each run writes the dump and report.csv into a new folder "
            "<output-dir>/YYYY-MM-DD_HHMMSS/."
        ),
    )
    parser.add_argument("input", help="LDS dump (Turtle, N-Triples, N-Quads, JSON-LD, RDF/XML; optionally .gz)")
    parser.add_argument("-c", "--config", required=True, help="YAML config file (see config.example.yaml)")
    parser.add_argument(
        "-o",
        "--output-dir",
        default="output",
        help="base folder for the run folders (default: ./output)",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=sorted(OUTPUT_FORMATS),
        default=DEFAULT_FORMAT,
        help=f"output format (default: {DEFAULT_FORMAT})",
    )
    parser.add_argument(
        "--input-format",
        choices=sorted(INPUT_FORMAT_ALIASES),
        help="input format, when it cannot be detected from the file extension",
    )
    parser.add_argument("--dataset-uri", help="override the config's dataset_uri for this run")
    parser.add_argument(
        "--validate",
        action="store_true",
        help="validate the output against the pinned SCHEMA-AP-NDE SHACL shapes",
    )
    return parser


def _error(message: str) -> None:
    print(f"lds2apnde: error: {message}", file=sys.stderr)


def main(argv: list[str] | None = None, now: datetime | None = None) -> int:
    args = build_parser().parse_args(argv)
    started = now or datetime.now()
    input_path = Path(args.input)

    # Checks that must pass before a run folder is created.
    try:
        if not input_path.is_file():
            raise InputError(f"Input file not found: {input_path}")
        detect_format(input_path, args.input_format)
        config = load_config(Path(args.config), args.dataset_uri)
        source = load(input_path, args.input_format)
    except (InputError, ConfigError) as exc:
        _error(str(exc))
        return EXIT_USAGE
    except Exception as exc:  # the input could not be parsed
        _error(f"cannot parse {input_path}: {exc}")
        return EXIT_USAGE

    if config.named_graph is not None and args.format != "nquads":
        print(f"lds2apnde: warning: named_graph is ignored for --format {args.format}", file=sys.stderr)

    run_dir = create_run_folder(Path(args.output_dir), started)
    report = Report()
    status = EXIT_OK
    try:
        graph = convert(source, config, report)
        stem, _ = strip_extensions(input_path)
        dump_path = run_dir / f"{stem}{OUTPUT_FORMATS[args.format]}"
        dump_path.write_bytes(serialize(graph, args.format, config.named_graph))
        if args.validate:
            from .validate import validate

            if validate(graph, report, report.record_ids):
                status = EXIT_FAILED
    except Exception as exc:
        report.add("", "", r.ERROR, f"{type(exc).__name__}: {exc}")
        _error(f"conversion failed: {exc}")
        status = EXIT_FAILED
    finally:
        report.write_csv(run_dir / REPORT_NAME)

    for line in report.summary_lines():
        print(line, file=sys.stderr)
    print(f"Output: {run_dir}", file=sys.stderr)
    return status


if __name__ == "__main__":
    sys.exit(main())
