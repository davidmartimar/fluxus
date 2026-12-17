"""
Is there a newer FLUXUS? One request to GitHub's public API for the latest release.

Only the request itself leaves the PC (your IP and "FLUXUS/<version>" as the
user agent). Nothing is downloaded or installed: FLUXUS just tells you and opens
the release page, where you download the installer yourself. Disable with
FLUXUS_UPDATE_CHECK=false.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional

from src.version import __version__

REPO = "davidmartimar/fluxus"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"


class UpdateError(Exception):
    """GitHub couldn't be reached or answered something unusable."""


@dataclass(frozen=True)
class Release:
    version: str      # "1.0.2"
    url: str          # the release page (download the installer from there)


def parse_version(text: str) -> tuple[int, ...]:
    """'v1.2.3' / '1.2' → (1, 2, 3) / (1, 2, 0). Non-numeric suffixes are ignored."""
    numbers = [int(n) for n in re.findall(r"\d+", text.strip().lstrip("vV").split("-")[0])]
    if not numbers:
        raise ValueError(f"not a version: {text!r}")
    return tuple((numbers + [0, 0, 0])[:3])


def _fetch_json(url: str, timeout: float = 6.0) -> dict:
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"FLUXUS/{__version__}",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def latest_release() -> Release:
    try:
        data = _fetch_json(LATEST_URL)
        version = parse_version(data["tag_name"])
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError, TypeError) as exc:
        raise UpdateError(str(getattr(exc, "reason", exc))) from exc
    return Release(".".join(map(str, version)), data.get("html_url") or RELEASES_PAGE)


def check(current: str = __version__) -> Optional[Release]:
    """The latest release if it's newer than `current`, else None. Raises UpdateError."""
    release = latest_release()
    return release if parse_version(release.version) > parse_version(current) else None
