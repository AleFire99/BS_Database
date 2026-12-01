"""SQL helper functions for the quality rules (#160)."""

import re
import sqlite3

from bs_database.translate.protected import _JAPANESE_RE

# an innermost bracket pair: Japanese inside is the owner rule (an unresolved span keeps it)
_BRACKETED = re.compile(r"[【《〔『「][^【《〔『「】》〕』」]*[】》〕』」]")


def jp_outside_brackets(text: str | None) -> int:
    """1 if ``text`` has a Japanese character outside ``【】《》〔〕『』「」``, else 0.

    Pairs are removed innermost first, so nested brackets are covered too.
    """
    if not text:
        return 0
    previous = None
    while previous != text:
        previous, text = text, _BRACKETED.sub("", text)
    return int(_JAPANESE_RE.search(text) is not None)


def register(conn: sqlite3.Connection) -> None:
    """Add the helper functions the rules call to ``conn``."""
    conn.create_function("jp_outside_brackets", 1, jp_outside_brackets, deterministic=True)
