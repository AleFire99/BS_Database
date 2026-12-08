"""The notices constants and their rows in the built database (#215)."""

import re
from pathlib import Path

from bs_database.notices import NOTICES, render_markdown

POLICY = Path(__file__).resolve().parents[1] / "docs" / "sources" / "policy.md"


def test_attribution_equals_the_policy_text() -> None:
    section = POLICY.read_text(encoding="utf-8").split("## 4. Redistribution and attribution")[1]
    block = re.search(r"```text\n(.*?)\n\s*```", section, re.S)
    assert block is not None
    policy = "\n".join(line.strip() for line in block.group(1).splitlines())
    assert NOTICES[0].kind == "attribution"
    assert NOTICES[0].text == policy


def test_kinds_are_the_four_expected_in_order() -> None:
    assert [n.kind for n in NOTICES] == ["attribution", "credit", "takedown", "data_licence"]
    assert "quickmt-ja-en" in NOTICES[1].text and "CC-BY-4.0" in NOTICES[1].text


def test_render_markdown_contains_every_text_line() -> None:
    md = render_markdown()
    for n in NOTICES:
        for line in n.text.split("\n"):
            assert line in md
