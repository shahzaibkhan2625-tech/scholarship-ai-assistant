"""Host comparison helpers (004 FR-SRC-1/2, research R-15).

One normalisation is used wherever two hosts are compared (candidate-link detection, candidate de-duplication, the
registry check), so `www.example.org` and `example.org` are the same host and a sub-domain of a page's own host is not
"a different site". Pure functions: no database, no network, no logging."""

__all__ = ["is_same_or_subdomain", "normalize_host"]


def normalize_host(value: str | None) -> str:
    """Lower-cases, drops user-info, port and a trailing root dot, and drops exactly one leading `www.`.

    `value` is a netloc or a bare host. Anything unusable (empty, only user-info or a port) gives `""`; the function
    never raises. `www2.example.org` and `awww.example.org` are left alone: only a literal leading `www.` is dropped."""
    if not value:
        return ""
    host = str(value).strip().lower()
    host = host.rsplit("@", 1)[-1]
    if host.startswith("[") and "]" in host:  # an IPv6 literal: keep what is inside the brackets, drop the port
        host = host[1 : host.index("]")]
    elif host.count(":") == 1:
        host, _, port = host.partition(":")
        if port and not port.isdigit():
            return ""
    if host.startswith("www."):
        host = host[len("www.") :]
    return host.rstrip(".")


def is_same_or_subdomain(host: str | None, own: str | None) -> bool:
    """True when `host` is `own` (after normalisation) or a sub-domain of it. A parent domain, a sibling sub-domain and
    a look-alike that merely ends with the same letters are not."""
    candidate, base = normalize_host(host), normalize_host(own)
    if not candidate or not base:
        return False
    return candidate == base or candidate.endswith("." + base)
