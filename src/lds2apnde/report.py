"""Run report: one CSV row per fallback or lossy event, plus a summary (design D9)."""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

# Rule names used in the report. Kept in one place so tests and docs can refer to them.
SKIPPED_NO_ARK = "skipped: no ARK"
DROPPED_DUPLICATE_VALUE = "dropped: duplicate value"
DROPPED_DUPLICATE_TERM_LABEL = "dropped: duplicate term label"
DROPPED_UNLABELLED_URI_VALUE = "dropped: URI value without label"
FALLBACK_UNLABELLED_TERM = "fallback: unlabelled term URI"
FALLBACK_DEFAULT_LICENSE = "fallback: default media license"
FALLBACK_SD_DATE_FROM_CREATED = "fallback: sdDatePublished from o:created"
MISSING_SD_DATE = "missing: no o:modified or o:created"
DROPPED_UNINTERPRETABLE_DATE = "dropped: uninterpretable date"
DROPPED_EXTRA_DATE = "dropped: extra date"
SHACL_VIOLATION = "shacl: violation"
SHACL_WARNING = "shacl: warning"
ERROR = "error"

CSV_COLUMNS = ("item", "omeka_id", "rule", "detail")


@dataclass(frozen=True)
class Event:
    item: str
    omeka_id: str
    rule: str
    detail: str


class Report:
    def __init__(self) -> None:
        self.events: list[Event] = []
        self.records_converted = 0
        self.items_selected = 0
        # record subject URI -> Omeka id, so SHACL results can be reported per item
        self.record_ids: dict = {}

    def add(self, item: str, omeka_id: str, rule: str, detail: str = "") -> None:
        self.events.append(Event(str(item), str(omeka_id), rule, detail))

    def rules(self) -> list[str]:
        return [event.rule for event in self.events]

    def counts(self) -> Counter:
        return Counter(self.rules())

    def has_violations(self) -> bool:
        return any(event.rule == SHACL_VIOLATION for event in self.events)

    def write_csv(self, path: Path) -> None:
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(CSV_COLUMNS)
            for event in self.events:
                writer.writerow((event.item, event.omeka_id, event.rule, event.detail))

    def summary_lines(self) -> list[str]:
        lines = [f"Items selected: {self.items_selected}", f"Records converted: {self.records_converted}"]
        counts = self.counts()
        if counts:
            lines.append("Report events:")
            width = max(len(rule) for rule in counts)
            lines.extend(f"  {rule.ljust(width)}  {count}" for rule, count in sorted(counts.items()))
        else:
            lines.append("Report events: none")
        return lines
