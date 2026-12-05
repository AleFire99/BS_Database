"""The term protection config of ``bsdb normalize`` (#159, ADR 0012).

Built from the glossary and the card name map: the resolver that gives the canonical English
of protected spans, and the symbol glyphs that are masked. No I/O.
"""

from collections.abc import Callable, Mapping

from bs_database.glossary import Glossary
from bs_database.translate.protect import GlossaryResolver, identity, kakasi_romaniser
from bs_database.translate.protected import ProtectionConfig
from bs_database.translate.types import TranslationResult


def _unbracket(text: str) -> str:
    """``『After you…』`` to ``After you…``; the resolver re-wraps with the source brackets."""
    return text.removeprefix("『").removesuffix("』")


def timings_map(glossary: Glossary) -> dict[str, str]:
    """Timing ``jp -> en`` with ``『』`` stripped from both sides.

    The resolver renders a span with the brackets of the source, so a value that kept its own
    would come out as ``『『…』』``.
    """
    return {_unbracket(e.jp): _unbracket(e.en) for e in glossary.entries.get("timings", ()) if e.en}


def symbol_glyphs(glossary: Glossary) -> tuple[str, ...]:
    """The one-character symbol glyphs, in glossary order."""
    return tuple(e.jp for e in glossary.entries.get("symbols", ()) if len(e.jp) == 1)


def card_name_map(
    batspi: Mapping[str, str], machine: Mapping[str, TranslationResult]
) -> dict[str, str]:
    """``name_jp -> name_en`` for the ``「…」`` spans: batspi names win over machine names.

    Names that are ``failed`` or ``pending`` are left out, so the resolver romanises them.
    """
    names = {
        jp: r.text for jp, r in machine.items() if r.status == "machine" and r.text is not None
    }
    names.update(batspi)
    return names


def _romaniser() -> Callable[[str], str]:
    try:
        return kakasi_romaniser()
    except ImportError:
        return identity


def build_protection(glossary: Glossary, card_names: Mapping[str, str]) -> ProtectionConfig:
    """Resolver (glossary, ``card_names``, timings, romaniser) and symbol glyphs."""
    resolver = GlossaryResolver(
        glossary, card_names=card_names, timings=timings_map(glossary), romanise=_romaniser()
    )
    return ProtectionConfig(resolver, symbol_glyphs(glossary))
