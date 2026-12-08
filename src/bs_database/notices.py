"""The attribution, credit, takedown and licence texts the database and release notes carry.

The attribution text is the one of ``docs/sources/policy.md`` section 4 (#215, ADR 0006). The
build writes these rows to the ``notices`` table; the release notes reuse ``render_markdown``.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Notice:
    kind: str
    text: str


ATTRIBUTION = Notice(
    "attribution",
    "Card data compiled from batspi.com (https://batspi.com/), a Japanese Battle Spirits"
    " fan wiki.\n"
    "Battle Spirits and all card names, texts and artwork are © BANDAI / SUNRISE and their"
    " respective rights holders.\n"
    "This is an unofficial fan project, not affiliated with or endorsed by BANDAI.\n"
    "English text is machine-translated unless marked otherwise.",
)

CREDIT = Notice(
    "credit",
    "English machine translation by the quickmt-ja-en model"
    " (https://huggingface.co/quickmt/quickmt-ja-en), licensed under CC-BY-4.0.",
)

TAKEDOWN = Notice(
    "takedown",
    "Rights holders can request removal by opening an issue at"
    " https://github.com/AleFire99/BS_Database/issues; the content is removed from the next"
    " release.",
)

DATA_LICENCE = Notice(
    "data_licence",
    "No licence is granted for the card data. The code that builds this database is licensed"
    " under GPL-3.0-or-later (https://github.com/AleFire99/BS_Database).",
)

NOTICES: tuple[Notice, ...] = (ATTRIBUTION, CREDIT, TAKEDOWN, DATA_LICENCE)


def render_markdown() -> str:
    """All notices as one markdown block (a paragraph per notice, lines kept)."""
    paragraphs = ["  \n".join(n.text.split("\n")) for n in NOTICES]
    return "\n\n".join(paragraphs) + "\n"
