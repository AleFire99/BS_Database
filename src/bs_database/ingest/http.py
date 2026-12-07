"""HTTP client with the policy gate (R1-R8, #67), see ``docs/sources/policy.md``.

This is the only module that imports ``requests`` (R1). Everything is serial: one request at
a time, paced by ``Settings.request_delay`` or the robots.txt ``Crawl-delay`` if larger, and
capped by ``Settings.max_requests``.
"""

import logging
import re
import time
import urllib.robotparser
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol, TypeVar

import requests

from bs_database.ingest.policy import (
    BASE_URL,
    StopRun,
    check_allowed,
    crawl_delay,
    is_challenge,
    local_check,
    split_robots,
)
from bs_database.settings import Settings

log = logging.getLogger(__name__)


class BudgetExhausted(StopRun):
    """The per-run request budget is used up: a clean stop, resume on the next run."""


class Blocked(StopRun):
    """A 403 or a challenge page: the site blocks us, stop the run (policy 3.5)."""


class RobotsUnavailable(StopRun):
    """robots.txt could not be read (anything but 200/404, a timeout or a challenge page)."""


class RetryAfterTooLong(StopRun):
    """The server asks to wait longer than ``MAX_RETRY_AFTER`` seconds."""


TRANSPORT_ERROR_REASON = "transport error"  # prefix of the Skipped reason
MAX_RETRY_AFTER = 300
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


class TransportError(Exception):
    """A network failure (timeout, connection error) reported by a ``Transport``."""

    def __init__(self, message: str, *, timeout: bool = False) -> None:
        super().__init__(message)
        self.timeout = timeout


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: Mapping[str, str]
    content: bytes

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")


class Transport(Protocol):
    def get(
        self, url: str, *, headers: Mapping[str, str], timeout: tuple[float, float]
    ) -> HttpResponse: ...

    def head(
        self, url: str, *, headers: Mapping[str, str], timeout: tuple[float, float]
    ) -> HttpResponse: ...


class Clock(Protocol):
    def monotonic(self) -> float: ...

    def sleep(self, seconds: float) -> None: ...


class SystemClock:
    def monotonic(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class RequestsTransport:
    """The only class that talks to ``requests``; redirects are never followed."""

    def __init__(self) -> None:
        self._session = requests.Session()

    def get(
        self, url: str, *, headers: Mapping[str, str], timeout: tuple[float, float]
    ) -> HttpResponse:
        try:
            resp = self._session.get(
                url, headers=dict(headers), timeout=timeout, allow_redirects=False
            )
        except requests.RequestException as exc:
            raise _transport_error(exc) from exc
        return HttpResponse(resp.status_code, dict(resp.headers), resp.content)

    def head(
        self, url: str, *, headers: Mapping[str, str], timeout: tuple[float, float]
    ) -> HttpResponse:
        """HEAD without following redirects (a redirect could leave the policy gate); no body."""
        try:
            resp = self._session.head(
                url, headers=dict(headers), timeout=timeout, allow_redirects=False
            )
        except requests.RequestException as exc:
            raise _transport_error(exc) from exc
        return HttpResponse(resp.status_code, dict(resp.headers), b"")


def _transport_error(exc: requests.RequestException) -> TransportError:
    if isinstance(exc, requests.Timeout):
        return TransportError(str(exc), timeout=True)
    if isinstance(
        exc,
        requests.ConnectionError
        | requests.exceptions.ChunkedEncodingError
        | requests.exceptions.ContentDecodingError,
    ):
        return TransportError(str(exc))
    raise exc


@dataclass(frozen=True)
class Fetched:
    url: str
    status: int
    content: bytes
    headers: Mapping[str, str]

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")


@dataclass(frozen=True)
class Skipped:
    """A URL that was not fetched; the run goes on."""

    url: str
    reason: str
    status: int | None = None


@dataclass(frozen=True)
class Checked:
    """The answer to a HEAD (or ranged GET) request for a URL; no body is kept."""

    url: str
    status: int
    content_type: str | None
    content_length: int | None


_T = TypeVar("_T")


def _header(resp: HttpResponse, name: str) -> str | None:
    for key, value in resp.headers.items():
        if key.lower() == name:
            return value
    return None


class Fetcher(Protocol):
    def local_gate(self, url: str) -> Skipped | None: ...

    def allowed(self, url: str) -> Skipped | None: ...

    def fetch(self, url: str) -> Fetched | Skipped: ...


class HttpClient:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: Transport | None = None,
        clock: Clock | None = None,
        backoff: tuple[float, ...] = (5.0, 15.0, 45.0),
    ) -> None:
        self._settings = settings
        self._backoff = backoff
        self._transport: Transport = transport or RequestsTransport()
        self._clock: Clock = clock or SystemClock()
        self._last_request: float | None = None
        self._robots: urllib.robotparser.RobotFileParser | None = None
        self._query_prefixes: list[str] = []
        self._delay = settings.request_delay
        self.requests_made = 0

    def _request(
        self, url: str, *, method: str = "GET", extra_headers: Mapping[str, str] | None = None
    ) -> HttpResponse:
        """One paced, budgeted, network request. Raises ``TransportError`` on failure."""
        if self.requests_made >= self._settings.max_requests:
            raise BudgetExhausted(f"request budget of {self._settings.max_requests} used up")
        if self._last_request is not None:
            wait = self._last_request + self._delay - self._clock.monotonic()
            if wait > 0:
                self._clock.sleep(wait)
        self.requests_made += 1
        try:
            send = self._transport.head if method == "HEAD" else self._transport.get
            return send(
                url,
                headers={"User-Agent": self._settings.user_agent, **(extra_headers or {})},
                timeout=(self._settings.connect_timeout, self._settings.read_timeout),
            )
        finally:
            self._last_request = self._clock.monotonic()

    @staticmethod
    def _retry_after(resp: HttpResponse) -> float | None:
        """``Retry-After`` in integer seconds; an HTTP-date (or junk) is ignored."""
        for key, value in resp.headers.items():
            if key.lower() == "retry-after" and re.fullmatch(r"\d+", value.strip()):
                return float(value.strip())
        return None

    def _wait(self, seconds: float) -> None:
        """Back off; the delay then counts from the end of the backoff ("on top")."""
        self._clock.sleep(seconds)
        self._last_request = self._clock.monotonic()

    def _load_robots(self) -> urllib.robotparser.RobotFileParser:
        """Fetch robots.txt once per client (paced and budgeted, no retries)."""
        if self._robots is not None:
            return self._robots
        url = f"{BASE_URL}robots.txt"
        try:
            resp = self._request(url)
        except TransportError as exc:
            raise RobotsUnavailable(f"robots.txt not fetched: {exc}") from exc
        if is_challenge(resp.text):
            raise RobotsUnavailable("robots.txt returned a challenge page")
        parser = urllib.robotparser.RobotFileParser()
        delay: float | None = None
        if resp.status == 200:
            lines, self._query_prefixes = split_robots(resp.text)
            parser.parse(lines)
            delay = crawl_delay(resp.text)
        elif resp.status == 404:
            parser.parse([])  # no rules: everything is allowed
        else:
            raise RobotsUnavailable(f"robots.txt returned status {resp.status}")
        parser.modified()
        self._robots = parser
        if delay is not None and delay > self._delay:
            self._delay = delay
        log.info(
            "request delay %.1f s (setting %.1f s, robots.txt Crawl-delay %s)",
            self._delay,
            self._settings.request_delay,
            delay,
        )
        return parser

    @property
    def request_delay(self) -> float:
        """The effective delay: ``max(Settings.request_delay, robots.txt Crawl-delay)``."""
        return self._delay

    def local_gate(self, url: str) -> Skipped | None:
        """Network-free part of the gate (off-site, deny list); never touches robots.txt."""
        if (reason := local_check(url)) is not None:
            log.warning("skip %s", reason)
            return Skipped(url, reason)
        return None

    def allowed(self, url: str) -> Skipped | None:
        """Policy gate: ``None`` if ``url`` may be fetched, else a ``Skipped``. Nothing is sent."""
        if (skipped := self.local_gate(url)) is not None:
            return skipped
        robots = self._load_robots()
        try:
            check_allowed(url, robots, self._query_prefixes)
        except StopRun as exc:
            log.warning("skip %s", exc)
            return Skipped(url, f"disallowed: {exc}")
        return None

    def _retrying(
        self,
        url: str,
        send: Callable[[], HttpResponse],
        handle: Callable[[HttpResponse], _T | Skipped | None],
    ) -> _T | Skipped:
        """Retry loop shared by ``fetch`` and ``check``.

        ``handle`` returns the final result, raises a ``StopRun``, or returns ``None`` when the
        response status is retryable.
        """
        for attempt in range(len(self._backoff) + 1):
            try:
                resp = send()
            except TransportError as exc:
                reason, status, retry_after = f"{TRANSPORT_ERROR_REASON}: {exc}", None, None
            else:
                if (final := handle(resp)) is not None:
                    return final
                reason, status = f"status {resp.status}", resp.status
                retry_after = self._retry_after(resp)
                if retry_after is not None and retry_after > MAX_RETRY_AFTER:
                    raise RetryAfterTooLong(f"Retry-After {retry_after:g} s: {url}")
            if attempt == len(self._backoff):
                log.warning("skip %s: %s, retries exhausted", url, reason)
                return Skipped(url, reason, status)
            wait = self._backoff[attempt]
            if retry_after is not None:
                wait = max(wait, retry_after)
            log.info("retry %s in %g s: %s", url, wait, reason)
            self._wait(wait)
        raise AssertionError("unreachable")  # pragma: no cover

    def fetch(self, url: str) -> Fetched | Skipped:
        """Gate, then fetch with retries; may raise ``Blocked``, ``RetryAfterTooLong``, etc."""
        if (skipped := self.allowed(url)) is not None:
            return skipped

        def handle(resp: HttpResponse) -> Fetched | Skipped | None:
            if resp.status == 403 or is_challenge(resp.text):
                raise Blocked(f"403 or challenge page: {url}")
            if resp.status == 200:
                return Fetched(url, resp.status, resp.content, resp.headers)
            if resp.status not in RETRY_STATUSES:
                log.warning("skip %s: status %s", url, resp.status)
                return Skipped(url, f"status {resp.status}", resp.status)
            return None

        return self._retrying(url, lambda: self._request(url), handle)

    def check(self, url: str) -> Checked | Skipped:
        """Gate, then HEAD ``url`` (a ranged GET if HEAD is refused with 405/501), no body kept.

        Any final status is reported as ``Checked`` (a 404 is an answer, not a failure); only a
        gate refusal or exhausted retries give ``Skipped``. A 403 raises ``Blocked``. Image
        bodies get no challenge check.
        """
        if (skipped := self.allowed(url)) is not None:
            return skipped

        def checked(resp: HttpResponse) -> Checked:
            length = _header(resp, "content-length")
            range_header = _header(resp, "content-range")
            if resp.status == 206 and range_header is not None:
                total = re.fullmatch(r"bytes\s+\S+/(\d+)", range_header.strip())
                length = total.group(1) if total is not None else length
            digits = length.strip() if length is not None else ""
            return Checked(
                url,
                resp.status,
                _header(resp, "content-type"),
                int(digits) if digits.isdigit() else None,
            )

        def send() -> HttpResponse:
            resp = self._request(url, method="HEAD")
            if resp.status in (405, 501):
                resp = self._request(url, extra_headers={"Range": "bytes=0-0"})
            return resp

        def handle(resp: HttpResponse) -> Checked | None:
            if resp.status == 403:
                raise Blocked(f"403: {url}")
            if resp.status in RETRY_STATUSES:
                return None
            return checked(resp)

        return self._retrying(url, send, handle)
