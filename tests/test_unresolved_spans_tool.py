import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))

from unresolved_spans import measure  # noqa: E402

GLOSSARY_DIR = Path(__file__).resolve().parent.parent / "data" / "glossary"


def test_measure_counts_only_the_unresolved_spans() -> None:
    texts = {"【アクセル】を持つ。『このスピリットの召喚時』", "【存在しない語】を持つ。"}
    by_class, total, timings = measure(texts, GLOSSARY_DIR)
    assert total == 2
    assert {k: dict(v) for k, v in by_class.items()} == {"bare_kw": {("【", "存在しない語"): 1}}
    assert not timings
