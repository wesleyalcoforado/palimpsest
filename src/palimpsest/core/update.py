"""New-version check, as in Marginalia: one anonymous GET for the latest published GitHub release,
compare with the running version, decide whether and when to tell the user. Qt-free.

The app never downloads or installs anything by itself: the notice only opens the release page."""
import json
import os
import re
import urllib.request
from dataclasses import dataclass
from typing import Optional

# The latest *published* release (GitHub ignores drafts, prereleases and releases marked "not latest",
# which is how the neural-pack release stays out of this).
API_URL = "https://api.github.com/repos/wesleyalcoforado/palimpsest/releases/latest"
ENV_URL = "PALIMPSEST_UPDATE_URL"          # overrides the address (tests, local tries)
INTERVAL_SECS = 24 * 3600
TIMEOUT = 5
MAX_BODY = 1024 * 1024

Version = "tuple[int, int, int]"


def parse_version(text: str) -> "Optional[tuple[int, int, int]]":
    """'v1.2.3' or '1.2.3' -> (1, 2, 3); anything else (pre-release suffixes included) -> None."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (text or "").strip())
    return tuple(int(g) for g in m.groups()) if m else None


def fmt(v: "tuple[int, int, int]") -> str:
    return ".".join(map(str, v))


@dataclass(frozen=True)
class Release:
    version: "tuple[int, int, int]"
    url: str


@dataclass(frozen=True)
class Check:
    kind: str                      # "new" | "uptodate" | "failed"
    release: "Optional[Release]" = None


@dataclass(frozen=True)
class Notice:
    kind: str                      # "show" | "uptodate" | "failed" | "nothing"
    release: "Optional[Release]" = None


def parse_release(body: str) -> "Optional[Release]":
    try:
        data = json.loads(body)
        version = parse_version(data["tag_name"])
        url = data["html_url"]
    except (ValueError, KeyError, TypeError):
        return None
    if version is None or not isinstance(url, str) or not url.startswith("https://"):
        return None
    return Release(version, url)


def evaluate(current: "tuple[int, int, int]", body: "Optional[str]") -> Check:
    release = parse_release(body) if body else None
    if release is None:
        return Check("failed")
    return Check("new", release) if release.version > current else Check("uptodate")


def notice(check: Check, skipped: "Optional[tuple[int, int, int]]", manual: bool) -> Notice:
    """What to show. A manual check always answers; an automatic one only speaks about a new version
    the user has not chosen to skip."""
    if check.kind == "new" and (manual or skipped != check.release.version):
        return Notice("show", check.release)
    if check.kind == "uptodate" and manual:
        return Notice("uptodate")
    if check.kind == "failed" and manual:
        return Notice("failed")
    return Notice("nothing")


def due(last_check: "Optional[float]", now: float) -> bool:
    return last_check is None or last_check > now or now - last_check >= INTERVAL_SECS


def endpoint() -> str:
    return os.environ.get(ENV_URL, "").strip() or API_URL


class _HttpsStaysHttps(urllib.request.HTTPRedirectHandler):
    """A redirect from https to plain http would hand us a forged release."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.full_url.startswith("https://") and not newurl.startswith("https://"):
            raise urllib.error.HTTPError(newurl, code, "https redirected to http", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str, app_version: str) -> "Optional[str]":
    """Plain GET, no cookies or identifiers (only the app name and version as User-Agent).
    None on any error, a status other than 200, or a body over 1 MiB."""
    opener = urllib.request.build_opener(_HttpsStaysHttps)
    req = urllib.request.Request(url, headers={"User-Agent": f"Palimpsest/{app_version}",
                                               "Accept": "application/vnd.github+json"})
    try:
        with opener.open(req, timeout=TIMEOUT) as resp:
            if resp.status != 200:
                return None
            data = resp.read(MAX_BODY + 1)
    except Exception:
        return None
    return data.decode("utf-8", "replace") if len(data) <= MAX_BODY else None


def run(current: "tuple[int, int, int]", skipped, manual: bool) -> "tuple[Check, Notice]":
    """Check now (blocking: run it on a worker thread)."""
    body = fetch(endpoint(), fmt(current))
    check = evaluate(current, body)
    return check, notice(check, skipped, manual)
