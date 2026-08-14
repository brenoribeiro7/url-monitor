"""Synchronous HTTP checking with check-time SSRF validation."""

import socket
import ssl
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv6Address, ip_address
from time import perf_counter_ns
from urllib.parse import urlsplit

import httpx

from url_monitor.models import CheckStatus, ErrorType

HTTP_TIMEOUT_SECONDS = 5.0
IPAddress = IPv4Address | IPv6Address


class UnsafeDestinationError(ValueError):
    """Raised when any destination address violates the SSRF policy."""


class DNSResolutionError(OSError):
    """Raised when a hostname cannot be resolved for an operational check."""


@dataclass(frozen=True, slots=True)
class CheckOutcome:
    """Non-persisted result returned by the check service."""

    status: CheckStatus
    status_code: int | None
    latency_ms: int
    error_type: ErrorType | None


def resolve_addresses(host: str, port: int) -> tuple[IPAddress, ...]:
    """Resolve all stream addresses for a hostname through the standard library."""
    try:
        records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise DNSResolutionError from exc

    addresses = tuple({ip_address(record[4][0]) for record in records})
    if not addresses:
        raise DNSResolutionError
    return addresses


def validate_check_destination(url: str) -> None:
    """Allow HTTP only when every resolved address is globally routable."""
    parsed = urlsplit(url)
    host = parsed.hostname
    if host is None:
        raise UnsafeDestinationError("Destination host is missing")

    try:
        literal_address = ip_address(host)
    except ValueError:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        addresses: Iterable[IPAddress] = resolve_addresses(host, port)
    else:
        addresses = (literal_address,)

    # Blocking the whole set prevents a public answer from masking a private one.
    if any(not address.is_global for address in addresses):
        raise UnsafeDestinationError("Destination resolves to a non-public IP address")


def build_http_client() -> httpx.Client:
    """Build the deliberately non-redirecting, environment-independent client."""
    transport = httpx.HTTPTransport(
        verify=True,
        trust_env=False,
        retries=0,
    )
    return httpx.Client(
        timeout=HTTP_TIMEOUT_SECONDS,
        follow_redirects=False,
        trust_env=False,
        transport=transport,
    )


def _elapsed_ms(start_ns: int, clock: Callable[[], int]) -> int:
    return max(0, (clock() - start_ns) // 1_000_000)


def _cause_contains(error: BaseException, kinds: type[BaseException]) -> bool:
    current: BaseException | None = error
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        if isinstance(current, kinds):
            return True
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return False


def _failure(
    error_type: ErrorType,
    start_ns: int,
    clock: Callable[[], int],
) -> CheckOutcome:
    return CheckOutcome(
        status=CheckStatus.DOWN,
        status_code=None,
        latency_ms=_elapsed_ms(start_ns, clock),
        error_type=error_type,
    )


def execute_check(
    url: str,
    *,
    clock: Callable[[], int] = perf_counter_ns,
) -> CheckOutcome:
    """Validate, execute, classify, and time one HTTP GET without reading its body."""
    start_ns = clock()
    try:
        validate_check_destination(url)
    except DNSResolutionError:
        return _failure(ErrorType.DNS_ERROR, start_ns, clock)

    try:
        with build_http_client() as client:
            # Streaming obtains the response status while avoiding body persistence.
            with client.stream("GET", url) as response:
                status_code = response.status_code
    except httpx.TimeoutException:
        return _failure(ErrorType.TIMEOUT, start_ns, clock)
    except socket.gaierror:
        return _failure(ErrorType.DNS_ERROR, start_ns, clock)
    except ssl.SSLError:
        return _failure(ErrorType.TLS_ERROR, start_ns, clock)
    except httpx.TransportError as exc:
        if _cause_contains(exc, socket.gaierror):
            error_type = ErrorType.DNS_ERROR
        elif _cause_contains(exc, ssl.SSLError):
            error_type = ErrorType.TLS_ERROR
        elif isinstance(exc, httpx.ConnectError):
            error_type = ErrorType.CONNECTION_ERROR
        else:
            error_type = ErrorType.NETWORK_ERROR
        return _failure(error_type, start_ns, clock)

    status = CheckStatus.UP if 200 <= status_code < 400 else CheckStatus.DOWN
    return CheckOutcome(
        status=status,
        status_code=status_code,
        latency_ms=_elapsed_ms(start_ns, clock),
        error_type=None,
    )
