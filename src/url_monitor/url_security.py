"""URL validation shared by registration and check-time SSRF controls."""

from ipaddress import ip_address
from urllib.parse import urlsplit

from pydantic import AnyHttpUrl


def validate_registration_url(url: AnyHttpUrl) -> AnyHttpUrl:
    """Reject credentials and known non-public literal destinations without DNS."""
    if url.username is not None or url.password is not None:
        raise ValueError("URL credentials are not allowed")

    host = urlsplit(str(url)).hostname
    if host is None:
        raise ValueError("URL host is required")

    normalized_host = host.rstrip(".").casefold()
    if normalized_host == "localhost" or normalized_host.endswith(".localhost"):
        raise ValueError("localhost is not allowed")

    try:
        address = ip_address(host)
    except ValueError:
        return url

    if not address.is_global:
        raise ValueError("IP address must be globally routable")
    return url
