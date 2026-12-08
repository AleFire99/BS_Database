"""Data classes of the deck validator (#234)."""

from dataclasses import dataclass, field

FORMATS = ("standard", "eternal")

# Violation codes, in the order the validator reports them.
UNKNOWN_NUMBER = "unknown_number"
TOO_FEW_CARDS = "too_few_cards"
TOO_MANY_CARDS = "too_many_cards"
BANNED = "banned"
NOT_IN_FORMAT = "not_in_format"
TOO_MANY_COPIES = "too_many_copies"
CONTRACT_KINDS = "contract_kinds"


@dataclass(frozen=True)
class Deck:
    """A parsed deck file: the format and the count per card number."""

    format: str
    cards: dict[str, int]


@dataclass(frozen=True)
class Violation:
    """One broken rule, with the card numbers it concerns."""

    code: str
    message: str
    numbers: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ValidationResult:
    """Outcome of validating a deck against a database."""

    format: str
    total: int
    violations: list[Violation]

    @property
    def legal(self) -> bool:
        return not self.violations
