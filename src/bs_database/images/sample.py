"""Stratified sample of ``printing_images.source_url``, by the ``card/<dir>/`` path segment."""

import random
import re
import sqlite3
from dataclasses import dataclass

MIN_PER_DIR = 5
_DIR = re.compile(r"/card/([^/]+)/")


@dataclass(frozen=True)
class SampleItem:
    url: str
    dir: str
    size: str  # image_sizes.code: "small" or "large"


def url_dir(url: str) -> str:
    """The ``<dir>`` of ``https://batspi.com/card/<dir>/[small/]<file>``, or ``"?"``."""
    match = _DIR.search(url)
    return match.group(1) if match else "?"


def _quotas(available: dict[str, int], n: int) -> dict[str, int]:
    """Per-dir counts: min(5, available) each, the rest proportional to the spare URLs."""
    base = {d: min(MIN_PER_DIR, count) for d, count in available.items()}
    spare = {d: available[d] - base[d] for d in available}
    rest = min(max(n - sum(base.values()), 0), sum(spare.values()))
    total_spare = sum(spare.values())
    quota = dict(base)
    if rest == 0 or total_spare == 0:
        return quota
    shares = {d: rest * spare[d] / total_spare for d in spare}
    for d, share in shares.items():
        quota[d] += int(share)
    left = rest - sum(int(share) for share in shares.values())
    by_fraction = sorted(spare, key=lambda d: (-(shares[d] - int(shares[d])), d))
    for d in by_fraction:
        if left == 0:
            break
        if quota[d] < available[d]:
            quota[d] += 1
            left -= 1
    return quota


def sample_urls(
    conn: sqlite3.Connection,
    n: int = 300,
    size: str = "large",
    prefix: str | None = None,
    seed: int = 0,
) -> list[SampleItem]:
    """A deterministic sample of about ``n`` image URLs, sorted by URL.

    ``size`` is ``large``, ``small`` or ``all``; ``prefix`` keeps one ``<dir>``. Every dir gets
    at least ``min(5, available)`` URLs (so the total can exceed a very small ``n``); the rest
    follows the dir sizes.
    """
    sql = (
        "SELECT DISTINCT i.source_url, s.code FROM printing_images i "
        "JOIN image_sizes s ON s.id = i.image_size_id"
    )
    params: tuple[str, ...] = ()
    if size != "all":
        sql += " WHERE s.code = ?"
        params = (size,)
    groups: dict[str, list[SampleItem]] = {}
    for url, code in conn.execute(sql + " ORDER BY i.source_url", params):
        d = url_dir(url)
        if prefix is None or d == prefix:
            groups.setdefault(d, []).append(SampleItem(url, d, code))
    quota = _quotas({d: len(items) for d, items in groups.items()}, n)
    chosen: list[SampleItem] = []
    for d, items in sorted(groups.items()):
        rng = random.Random(f"{seed}:{d}")
        chosen.extend(rng.sample(items, quota[d]))
    return sorted(chosen, key=lambda item: item.url)
