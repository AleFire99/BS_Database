"""Sampled link check of the image URLs in the built database (#208, ADR 0015).

No image is downloaded or stored: only HEAD requests are sent.
"""

from bs_database.images.check import CheckReport, outcome, run_check, write_check_report
from bs_database.images.sample import SampleItem, sample_urls, url_dir

__all__ = [
    "CheckReport",
    "SampleItem",
    "outcome",
    "run_check",
    "sample_urls",
    "url_dir",
    "write_check_report",
]
