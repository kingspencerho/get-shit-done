"""
Research Helper Module
-----------------------
Before an interview, automatically gather:
  * Recent company news (via Google News RSS — no API key required)
  * Interviewer's public LinkedIn summary (template-guided manual research)
  * Company financials / funding highlights (Crunchbase public pages)
  * Recent product launches or press releases
  * Glassdoor culture summary

Outputs a compact briefing document (plain text + optional DOCX/PDF).

No paid APIs required for basic functionality.
"""

import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from .config import CONFIG
from .utils import polite_get, extract_text, print_header
from .document_generator import OUTPUT_DIR

logger = logging.getLogger("job_search.research_helper")


# ── News fetcher via Google News RSS ──────────────────────────────────────────

def _fetch_google_news_rss(query: str, max_items: int = 5) -> list[dict]:
    """
    Fetch recent news for *query* from Google News RSS (no auth needed).
    Returns list of {title, link, published} dicts.
    """
    encoded = quote_plus(query)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
    resp = polite_get(url, delay=CONFIG["request_delay_seconds"], respect_robots=False)
    if resp is None:
        return []

    soup = BeautifulSoup(resp.text, "xml")
    items = []
    for item in soup.find_all("item")[:max_items]:
        title = item.find("title")
        link = item.find("link")
        pub = item.find("pubDate")
        items.append({
            "title": title.get_text(strip=True) if title else "",
            "link": link.get_text(strip=True) if link else "",
            "published": pub.get_text(strip=True) if pub else "",
        })
    return items


# ── Crunchbase public page scraper ─────────────────────────────────────────────

def _fetch_crunchbase_snippet(company_name: str) -> str:
    """
    Attempt to get a brief description from Crunchbase's public profile.
    Returns plain text or empty string.
    """
    slug = company_name.lower().replace(" ", "-")
    url = f"https://www.crunchbase.com/organization/{slug}"
    resp = polite_get(url, delay=CONFIG["request_delay_seconds"],
                      respect_robots=CONFIG["respect_robots_txt"])
    if resp is None:
        return ""
    text = extract_text(resp.text, max_chars=2000)
    return text


# ── LinkedIn interviewer research guide ───────────────────────────────────────

def generate_interviewer_research_checklist(interviewer_name: str, company: str) -> str:
    """
    Return a step-by-step manual research checklist for an interviewer.
    LinkedIn automation is ToS-violating so we generate a guided checklist instead.
    """
    return f"""
Interviewer Research Checklist: {interviewer_name} @ {company}
{'='*55}

1. LinkedIn (manual — search: "{interviewer_name} {company}")
   [ ] Current role and tenure
   [ ] Previous companies and roles
   [ ] Posts / articles they've written recently
   [ ] Shared connections you can mention
   [ ] Skills they endorse / are endorsed for

2. Twitter / X (search: "{interviewer_name}" OR company hashtags)
   [ ] Any recent posts about their work or industry
   [ ] Topics they engage with

3. Company blog / press releases
   [ ] Any bylines from this person?
   [ ] Projects or teams they're associated with

4. GitHub / portfolio (if technical role)
   [ ] Public repos or contributions
   [ ] Tech stack preferences

Questions to prepare based on their background:
   - "I noticed you've worked in [X] — how does that inform your approach here?"
   - "I read your post on [Y] — I'd love to hear more about that."
   - "What attracted you to {company}?"
"""


# ── Company briefing builder ───────────────────────────────────────────────────

def build_company_briefing(
    company_name: str,
    role: str = "",
    interviewers: Optional[list[str]] = None,
) -> dict:
    """
    Assemble a pre-interview briefing for *company_name*.
    Returns a dict of briefing sections.
    """
    print_header(f"Building Interview Briefing: {company_name}")

    briefing: dict = {
        "company": company_name,
        "role": role,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "recent_news": [],
        "crunchbase_snippet": "",
        "interviewer_checklists": [],
    }

    # Recent news
    print("  [+] Fetching recent news ...")
    news = _fetch_google_news_rss(f'"{company_name}"', max_items=8)
    briefing["recent_news"] = news
    if news:
        print(f"      Found {len(news)} articles.")
    else:
        print("      No news found (check internet connection).")

    # Crunchbase
    print("  [+] Checking Crunchbase ...")
    cb = _fetch_crunchbase_snippet(company_name)
    briefing["crunchbase_snippet"] = cb[:500] if cb else ""

    # Interviewer checklists
    if interviewers:
        for name in interviewers:
            checklist = generate_interviewer_research_checklist(name, company_name)
            briefing["interviewer_checklists"].append({
                "name": name,
                "checklist": checklist,
            })

    return briefing


def _format_briefing_text(briefing: dict) -> str:
    """Render a briefing dict to a human-readable text block."""
    lines = [
        f"PRE-INTERVIEW BRIEFING",
        f"Company : {briefing['company']}",
        f"Role    : {briefing.get('role','N/A')}",
        f"Created : {briefing['generated_at']}",
        "",
        "── RECENT NEWS ──────────────────────────────────────────",
    ]
    for item in briefing.get("recent_news", []):
        lines.append(f"  • {item['title']}")
        lines.append(f"    {item['link']}")
        lines.append(f"    Published: {item['published']}")
        lines.append("")

    if briefing.get("crunchbase_snippet"):
        lines += [
            "── CRUNCHBASE SNAPSHOT ──────────────────────────────────",
            briefing["crunchbase_snippet"],
            "",
        ]

    for ic in briefing.get("interviewer_checklists", []):
        lines += [
            ic["checklist"],
            "",
        ]

    return "\n".join(lines)


def save_briefing(briefing: dict) -> str:
    """Save briefing to a text file and return path."""
    slug = briefing["company"].lower().replace(" ", "_")
    filename = OUTPUT_DIR / f"briefing_{slug}_{datetime.now().strftime('%Y%m%d')}.txt"
    text = _format_briefing_text(briefing)
    filename.write_text(text)
    logger.info("Briefing saved: %s", filename)
    return str(filename)


# ── Interactive flow ───────────────────────────────────────────────────────────

def interactive_research_helper(config: dict) -> None:
    """CLI entry point for interview research helper."""
    print_header("Pre-Interview Research Helper")

    company = input("  Company name: ").strip()
    role = input("  Role you're interviewing for: ").strip()

    interviewers_raw = input(
        "  Interviewer names (comma-separated, or Enter to skip): "
    ).strip()
    interviewers = (
        [n.strip() for n in interviewers_raw.split(",") if n.strip()]
        if interviewers_raw else None
    )

    briefing = build_company_briefing(company, role, interviewers)
    text = _format_briefing_text(briefing)

    print("\n" + "=" * 60)
    print(text)
    print("=" * 60)

    save = input("\n  Save briefing to file? [Y/n]: ").strip().lower()
    if save not in ("n", "no"):
        path = save_briefing(briefing)
        print(f"\n  Briefing saved to: {path}")
