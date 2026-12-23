"""Request checks that protect a local server from other websites.

* Host header: only names of this machine are accepted. This blocks DNS
  rebinding, where a remote site points its own name at 127.0.0.1.
* Requests that change data (anything but GET, HEAD and OPTIONS) must carry the
  ``X-Asamblea`` header and, if the browser sends ``Origin``, come from an
  allowed host. Another site cannot add a custom header to a cross-origin
  request without a CORS preflight, and this server never allows one.
* The API answers nothing to another site, not even a GET: some reads do work (a
  library is checked against its folders when it is listed), and an image tag on
  another page must not set them off. Browsers say where a request comes from in
  ``Sec-Fetch-Site``; a request without it (curl, an old browser) is let through.
* No page may frame this one, so nobody can dress it up and borrow the person's
  clicks; and the page loads nothing from outside and runs no inline script.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from urllib.parse import urlsplit

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from asamblea.texts import text

REQUEST_HEADER = "X-Asamblea"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
LOCAL_HOSTNAMES = frozenset({"127.0.0.1", "localhost", "::1"})
API_PREFIX = "/api/"
OTHER_SITES = frozenset({"cross-site", "same-site"})
# Inline styles are attributes the page sets on its own bars and faces; images may be
# the picture a person gives a profile. Nothing else comes from anywhere but here.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)
RESPONSE_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def hostname_of(host_header: str) -> str:
    """``"localhost:8000"`` -> ``"localhost"``; ``"[::1]:8000"`` -> ``"::1"``."""
    host_header = host_header.strip().lower()
    if host_header.startswith("["):
        return host_header[1 : host_header.find("]")]
    return host_header.split(":", 1)[0]


def _reject(status: int, key: str) -> Response:
    return JSONResponse({"detail": text(key)}, status_code=status)


def _protected(response: Response) -> Response:
    for name, value in RESPONSE_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


def local_only_middleware(extra_hosts: Iterable[str] = ()):
    allowed = LOCAL_HOSTNAMES | {h.lower() for h in extra_hosts}

    async def middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if hostname_of(request.headers.get("host", "")) not in allowed:
            return _protected(_reject(400, "errors.bad_host"))
        from_other_site = request.headers.get("sec-fetch-site", "").lower() in OTHER_SITES
        if from_other_site and request.url.path.startswith(API_PREFIX):
            return _protected(_reject(403, "errors.bad_origin"))
        if request.method not in SAFE_METHODS:
            origin = request.headers.get("origin")
            if origin and (urlsplit(origin).hostname or "") not in allowed:
                return _protected(_reject(403, "errors.bad_origin"))
            if request.headers.get(REQUEST_HEADER) != "1":
                return _protected(_reject(403, "errors.missing_request_header"))
        return _protected(await call_next(request))

    return middleware
