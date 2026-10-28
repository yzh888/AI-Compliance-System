"""
Non-intrusive website observation for the Cybersecurity Agent (NFR S01).

HttpObserver only does what a normal browser does: one TLS handshake and a GET of
the home page and privacy page. demo:// endpoints are served from
backend/data/websites so the demo works without internet access.
"""

from __future__ import annotations

import asyncio
import json
import re
import socket
import ssl
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import httpx

from ..config import DATA_DIR, settings
from ..models.scan import Observation

TRACKER_PATTERNS = {
    "Google Analytics": r"googletagmanager\.com|google-analytics\.com|gtag\(",
    "Meta Pixel": r"connect\.facebook\.net|fbq\(",
    "Hotjar": r"static\.hotjar\.com",
    "TikTok Pixel": r"analytics\.tiktok\.com",
}
CONSENT_PATTERNS = r"cookie[- ]?consent|cookiebot|onetrust|accept (all )?cookies|cookie banner"
# W01 hardening headers read from the normal home-page response (nothing is probed).
SECURITY_HEADERS = ("strict-transport-security", "content-security-policy")


class ObservationError(Exception):
    pass


def observe_html(home_html: str, privacy_html: str | None, privacy_url: str | None) -> Observation:
    trackers = [name for name, pat in TRACKER_PATTERNS.items() if re.search(pat, home_html, re.I)]
    return Observation(
        https_reachable=True,
        tracking_scripts=trackers,
        consent_banner_present=bool(re.search(CONSENT_PATTERNS, home_html, re.I)),
        privacy_notice_text=_strip_html(privacy_html) if privacy_html else None,
        privacy_notice_url=privacy_url,
    )


def _strip_html(html: str) -> str:
    html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


async def observe(endpoint: str) -> Observation:
    if endpoint.startswith("demo://"):
        return _observe_fixture(endpoint.removeprefix("demo://"))
    return await _observe_http(endpoint)


def _observe_fixture(site: str) -> Observation:
    folder = DATA_DIR / "websites" / site
    if not folder.exists():
        raise ObservationError(f"demo site '{site}' is unreachable")
    meta = json.loads((folder / "tls.json").read_text(encoding="utf-8"))
    privacy = folder / "privacy.html"
    obs = observe_html((folder / "index.html").read_text(encoding="utf-8"),
                       privacy.read_text(encoding="utf-8") if privacy.exists() else None,
                       f"demo://{site}/privacy" if privacy.exists() else None)
    obs.certificate_host_match = meta["host_match"]
    obs.certificate_valid_until = meta["valid_until"]
    if "headers" in meta:
        obs.security_headers = {k.lower(): v for k, v in meta["headers"].items()}
    return obs


async def _observe_http(endpoint: str) -> Observation:
    url = endpoint if "://" in endpoint else f"https://{endpoint}"
    host = urlparse(url).hostname
    if not host:
        raise ObservationError(f"'{endpoint}' is not a valid website address")
    host_match, valid_until = await asyncio.to_thread(_check_certificate, host)
    try:
        async with httpx.AsyncClient(timeout=settings.scan_timeout_s, follow_redirects=True,
                                     headers={"User-Agent": "AI-Compliance-Scanner/0.1 (authorised)"}) as client:
            home = await client.get(url)
            privacy_url = _find_privacy_link(home.text, str(home.url))
            privacy_html = (await client.get(privacy_url)).text if privacy_url else None
    except httpx.HTTPError as exc:
        raise ObservationError(f"could not load {url}: {exc}") from exc
    obs = observe_html(home.text, privacy_html, privacy_url)
    obs.certificate_host_match, obs.certificate_valid_until = host_match, valid_until
    obs.security_headers = {k.lower(): v for k, v in home.headers.items() if k.lower() in SECURITY_HEADERS}
    return obs


def _check_certificate(host: str) -> tuple[bool, str | None]:
    """W01: one TLS handshake; returns (certificate matches host, expiry date)."""
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((host, 443), timeout=settings.scan_timeout_s) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as tls:
                cert = tls.getpeercert()
        expires = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        return True, expires.date().isoformat()
    except ssl.SSLCertVerificationError:
        return False, None
    except OSError as exc:
        raise ObservationError(f"HTTPS endpoint {host}:443 unreachable ({exc})") from exc


def _find_privacy_link(html: str, base: str) -> str | None:
    match = re.search(r'href="([^"]*privacy[^"]*)"', html, re.I)
    return urljoin(base, match.group(1)) if match else None
