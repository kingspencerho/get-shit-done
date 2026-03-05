"""
Shared utilities: polite HTTP fetching, robots.txt checking, text helpers.
"""

import time
import re
import logging
import urllib.robotparser
from urllib.parse import urlparse, urljoin
from typing import Optional

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger("job_search.utils")

# ── Session singleton with sensible headers ────────────────────────────────────
_SESSION: Optional[requests.Session] = None


def get_session() -> requests.Session:
    global _SESSION
    if _SESSION is None:
        _SESSION = requests.Session()
        _SESSION.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (compatible; JobSearchBot/1.0; "
                "+https://github.com/KingSpencerHo/job-search-automation)"
            ),
            "Accept-Language": "en-US,en;q=0.9",
        })
    return _SESSION


# ── robots.txt cache ──────────────────────────────────────────────────────────
_ROBOTS_CACHE: dict[str, urllib.robotparser.RobotFileParser] = {}


def can_fetch(url: str, respect: bool = True) -> bool:
    """Return True if our bot is allowed to fetch *url* per robots.txt."""
    if not respect:
        return True
    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    if origin not in _ROBOTS_CACHE:
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(urljoin(origin, "/robots.txt"))
        try:
            rp.read()
        except Exception:
            # If we can't read robots.txt, assume allowed
            rp = None
        _ROBOTS_CACHE[origin] = rp
    rp = _ROBOTS_CACHE[origin]
    if rp is None:
        return True
    return rp.can_fetch("*", url)


def polite_get(
    url: str,
    delay: float = 2.0,
    respect_robots: bool = True,
    timeout: int = 15,
) -> Optional[requests.Response]:
    """
    Fetch *url* with a polite delay.  Returns None if disallowed or on error.
    """
    if not can_fetch(url, respect_robots):
        logger.warning("robots.txt disallows fetching: %s", url)
        return None
    time.sleep(delay)
    try:
        resp = get_session().get(url, timeout=timeout)
        resp.raise_for_status()
        return resp
    except requests.RequestException as exc:
        logger.error("Request failed for %s: %s", url, exc)
        return None


def extract_text(html: str, max_chars: int = 8000) -> str:
    """Strip HTML tags and return plain text (truncated to max_chars)."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    text = soup.get_text(separator=" ", strip=True)
    text = re.sub(r"\s{2,}", " ", text)
    return text[:max_chars]


def slugify(text: str) -> str:
    """Convert text to a safe filename slug."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    return text


def prompt_list(prompt: str) -> list[str]:
    """Ask user to enter comma-separated values; return stripped list."""
    raw = input(prompt).strip()
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def confirm(prompt: str) -> bool:
    """Simple y/n confirmation."""
    ans = input(f"{prompt} [y/N]: ").strip().lower()
    return ans in ("y", "yes")


def print_header(title: str) -> None:
    width = 60
    print("\n" + "=" * width)
    print(f"  {title}")
    print("=" * width)


def truncate(text: str, max_len: int = 120) -> str:
    return text if len(text) <= max_len else text[:max_len - 3] + "..."
