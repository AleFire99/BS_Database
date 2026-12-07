"""Scraping policy helpers (R1-R8, #66), see ``docs/sources/policy.md``."""

import urllib.robotparser

BASE_URL = "https://batspi.com/"
USER_AGENT = "bs-database/0.2.0 (+https://github.com/AleFire99/BS_Database)"
DENY_MARKERS = ("cmd=", "plugin=", "word=", "NextCard.php", "bbs/")
CHALLENGE_MARKERS = ("Just a moment", "cf-chl", "challenge-platform", "cf-browser-verification")


class StopRun(Exception):
    """Raised when the policy requires the run to stop."""


def split_robots(text: str) -> tuple[list[str], list[str]]:
    """Return ``(lines for urllib.robotparser, raw Disallow prefixes ending in "?")``.

    ``urllib.robotparser`` normalises the rule ``/?`` to ``/`` and would block the whole site,
    so such rules are checked here by plain prefix match instead.
    """
    lines: list[str] = []
    prefixes: list[str] = []
    for line in text.splitlines():
        key, _, value = line.partition(":")
        value = value.strip()
        if key.strip().lower() == "disallow" and value.endswith("?") and "&" not in value:
            prefixes.append(value)
        else:
            lines.append(line)
    return lines, prefixes


def crawl_delay(text: str, user_agent: str = USER_AGENT) -> float | None:
    """The ``Crawl-delay`` of the robots.txt group for ``user_agent`` (else ``*``), or ``None``.

    Groups follow RFC 9309: a group is a run of ``User-agent`` lines and the rules after it, up
    to the next ``User-agent`` line; blank lines and comments do not end a group. The stdlib
    ``urllib.robotparser`` (Python 3.12) ends a group at a blank line and so misses the
    ``Crawl-delay: 10`` of batspi.com, which sits after blank lines in the ``*`` group (#207).
    """
    token = user_agent.split("/", 1)[0].strip().lower()
    delays: dict[str, float] = {}
    agents: list[str] = []
    in_rules = False
    for raw in text.splitlines():
        key, _, value = raw.split("#", 1)[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if in_rules:
                agents, in_rules = [], False
            agents.append(value.lower())
        elif key:
            in_rules = True
            if key == "crawl-delay" and agents:
                try:
                    delay = float(value)
                except ValueError:
                    continue
                for agent in agents:
                    delays.setdefault(agent, delay)
    return delays.get(token, delays.get("*"))


def local_check(url: str) -> str | None:
    """Network-free policy checks (off-site, deny list): the reason to skip ``url``, or ``None``."""
    if not url.startswith(BASE_URL):
        return "disallowed: off-site"
    if any(marker in url for marker in DENY_MARKERS):
        return f"disallowed: deny list: {url}"
    return None


def check_allowed(
    url: str, robots: urllib.robotparser.RobotFileParser, query_prefixes: list[str]
) -> None:
    if any(marker in url for marker in DENY_MARKERS):
        raise StopRun(f"deny list: {url}")
    rest = url.removeprefix(BASE_URL.rstrip("/"))
    if any(rest.startswith(prefix) for prefix in query_prefixes):
        raise StopRun(f"robots.txt disallows: {url}")
    if not robots.can_fetch(USER_AGENT, url):
        raise StopRun(f"robots.txt disallows: {url}")


def is_challenge(text: str) -> bool:
    return any(marker in text for marker in CHALLENGE_MARKERS)
