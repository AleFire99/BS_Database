"""Run the HEAD link check over a sample and write ``check.json`` (#208)."""

import json
import logging
import os
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from bs_database.images.sample import SampleItem
from bs_database.ingest.http import Checked, Skipped
from bs_database.ingest.policy import StopRun

log = logging.getLogger(__name__)


class LinkChecker(Protocol):
    @property
    def request_delay(self) -> float: ...

    def check(self, url: str) -> Checked | Skipped: ...


CheckReport = dict[str, Any]
OUTCOMES = ("ok", "not_found", "not_image", "error")


def outcome(result: Checked | Skipped) -> str:
    """ok (2xx and image/*), not_found (404/410), not_image (2xx but not image/*), else error."""
    if isinstance(result, Skipped):
        return "error"
    if result.status in (404, 410):
        return "not_found"
    if 200 <= result.status < 300:
        content_type = (result.content_type or "").lower()
        return "ok" if content_type.startswith("image/") else "not_image"
    return "error"


def run_check(
    client: LinkChecker,
    items: Sequence[SampleItem],
    *,
    db: str,
    size: str,
) -> CheckReport:
    """Check every item; a ``StopRun`` ends the run early and is recorded as ``stopped``."""
    results: list[dict[str, Any]] = []
    stopped: str | None = None
    for item in items:
        try:
            answer = client.check(item.url)
        except StopRun as exc:
            stopped = f"{type(exc).__name__}: {exc}"
            log.error("check stopped: %s", stopped)
            break
        results.append(
            {
                "url": item.url,
                "dir": item.dir,
                "size": item.size,
                "status": answer.status,
                "content_type": answer.content_type if isinstance(answer, Checked) else None,
                "content_length": answer.content_length if isinstance(answer, Checked) else None,
                "outcome": outcome(answer),
            }
        )
    summary: dict[str, dict[str, int]] = {}
    for row in results:
        counts = summary.setdefault(row["dir"], dict.fromkeys(("checked", *OUTCOMES), 0))
        counts["checked"] += 1
        counts[row["outcome"]] += 1
    report: CheckReport = {
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "db": db,
        "size": size,
        "sample": len(items),
        "delay_s": client.request_delay,
        "results": results,
        "summary": dict(sorted(summary.items())),
    }
    if stopped is not None:
        report["stopped"] = stopped
    return report


def write_check_report(report: CheckReport, path: Path) -> None:
    """Write the report atomically (temporary file, then rename)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
