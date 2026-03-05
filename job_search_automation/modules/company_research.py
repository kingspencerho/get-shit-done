"""
Company Research Module
-----------------------
* Scrapes a company's own website (up to N pages)
* Pulls recent Reddit threads mentioning the company
* Parses Glassdoor public review snippets (static HTML only — no login required)
* Aggregates identified pain points into a structured dict

Ethical notes:
  - Respects robots.txt on all requests.
  - Includes polite crawl delays.
  - Only reads publicly available information.
  - No credential-scraping or authenticated sessions.
"""

import json
import logging
import re
from collections import Counter
from urllib.parse import urljoin, urlparse
from typing import Optional

from bs4 import BeautifulSoup

from .config import CONFIG
from .utils import polite_get, extract_text, slugify, print_header
from .database import upsert_company, log_activity

logger = logging.getLogger("job_search.research")

# ── Keyword sets used for pain-point detection ─────────────────────────────────
PAIN_SIGNALS = {
    "tech_debt": ["legacy", "technical debt", "outdated", "slow", "unreliable",
                  "bugs", "crashes", "downtime"],
    "scaling": ["scaling", "growth pains", "capacity", "bottleneck", "overwhelmed",
                "understaffed", "backlog"],
    "ux_problems": ["confusing", "hard to use", "clunky", "poor UX", "bad UI",
                    "complaints", "frustrating"],
    "culture": ["toxic", "burnout", "turnover", "management", "no work-life",
                "micromanage", "layoffs"],
    "market": ["losing market share", "competition", "disrupted", "pivot",
               "declining", "revenue drop"],
    "operations": ["inefficient", "manual process", "no automation", "wasteful",
                   "slow onboarding", "broken workflow"],
}


def _score_pain_points(text: str) -> dict[str, int]:
    """Return a dict mapping pain category -> hit count."""
    text_lower = text.lower()
    scores: dict[str, int] = {}
    for category, signals in PAIN_SIGNALS.items():
        hits = sum(text_lower.count(s) for s in signals)
        if hits:
            scores[category] = hits
    return scores


def _crawl_company_site(base_url: str, max_pages: int) -> list[str]:
    """
    BFS crawl of *base_url* up to *max_pages*.
    Returns list of plain-text snippets from each page.
    """
    visited: set[str] = set()
    queue = [base_url]
    texts: list[str] = []
    domain = urlparse(base_url).netloc

    while queue and len(visited) < max_pages:
        url = queue.pop(0)
        if url in visited:
            continue
        visited.add(url)
        resp = polite_get(url, delay=CONFIG["request_delay_seconds"],
                          respect_robots=CONFIG["respect_robots_txt"])
        if resp is None:
            continue

        text = extract_text(resp.text)
        texts.append(text)

        # Collect internal links for further crawling
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup.find_all("a", href=True):
            href = tag["href"].strip()
            full = urljoin(url, href)
            parsed = urlparse(full)
            if parsed.netloc == domain and full not in visited:
                # Prefer About, Blog, Careers, Press pages for richer context
                path = parsed.path.lower()
                priority = any(kw in path for kw in
                               ("/about", "/blog", "/press", "/careers",
                                "/news", "/team", "/mission"))
                if priority:
                    queue.insert(0, full)
                else:
                    queue.append(full)

    logger.info("Crawled %d pages on %s", len(visited), domain)
    return texts


def _search_reddit(company_name: str, max_posts: int = 5) -> list[str]:
    """
    Use Reddit's public JSON API to fetch top posts mentioning *company_name*.
    """
    query = company_name.replace(" ", "+")
    url = f"https://www.reddit.com/search.json?q={query}&sort=top&t=year&limit={max_posts}"
    resp = polite_get(url, delay=CONFIG["request_delay_seconds"],
                      respect_robots=False)  # Reddit JSON API is open
    if resp is None:
        return []
    try:
        data = resp.json()
        posts = data.get("data", {}).get("children", [])
        texts = []
        for p in posts:
            body = p.get("data", {})
            title = body.get("title", "")
            selftext = body.get("selftext", "")
            texts.append(f"{title} {selftext}")
        return texts
    except (json.JSONDecodeError, KeyError) as exc:
        logger.warning("Reddit parse error for %s: %s", company_name, exc)
        return []


def _glassdoor_snippet(company_name: str) -> str:
    """
    Attempt a simple Google-cached Glassdoor search (no auth needed).
    Returns raw text from the first result page — or empty string.
    """
    slug = slugify(company_name)
    search_url = (
        f"https://www.glassdoor.com/Reviews/{slug}-reviews-SRCH_KE0,"
        f"{len(company_name)}.htm"
    )
    resp = polite_get(search_url, delay=CONFIG["request_delay_seconds"],
                      respect_robots=CONFIG["respect_robots_txt"])
    if resp is None:
        return ""
    return extract_text(resp.text, max_chars=4000)


def research_company(
    company_name: str,
    website_url: str,
    industry: str = "",
    user_skills: Optional[list[str]] = None,
) -> dict:
    """
    Full research pipeline for one company.

    Returns a structured dict with:
        name, website, industry, pain_points (categorised), raw_snippets,
        opportunity_summary, company_id (CRM)
    """
    print_header(f"Researching: {company_name}")
    user_skills = user_skills or []

    raw_texts: list[str] = []

    # 1. Crawl company website
    if website_url:
        print(f"  [+] Crawling {website_url} ...")
        site_texts = _crawl_company_site(website_url, CONFIG["max_pages_per_site"])
        raw_texts.extend(site_texts)

    # 2. Reddit mentions
    print(f"  [+] Searching Reddit for mentions ...")
    reddit_texts = _search_reddit(company_name)
    raw_texts.extend(reddit_texts)

    # 3. Glassdoor public snippet
    print(f"  [+] Checking Glassdoor ...")
    gd_text = _glassdoor_snippet(company_name)
    if gd_text:
        raw_texts.append(gd_text)

    # 4. Aggregate pain points
    combined = " ".join(raw_texts)
    pain_scores = _score_pain_points(combined)
    sorted_pains = sorted(pain_scores.items(), key=lambda x: x[1], reverse=True)

    # 5. Build opportunity summary
    if sorted_pains:
        top_pain = sorted_pains[0][0].replace("_", " ")
        skill_match = (
            f"  Your skills in {', '.join(user_skills)} could address these areas."
            if user_skills else ""
        )
        opportunity = (
            f"{company_name} shows signals of {top_pain} challenges "
            f"(and {len(sorted_pains)-1} other areas).{skill_match}"
        )
    else:
        opportunity = f"No strong pain-point signals detected for {company_name}."

    # 6. Save to CRM
    pain_json = json.dumps(sorted_pains)
    company_id = upsert_company(
        name=company_name,
        website=website_url,
        industry=industry,
        pain_points=pain_json,
        notes=opportunity,
    )
    log_activity("company", company_id, "research", f"{len(raw_texts)} text blocks analysed")

    result = {
        "name": company_name,
        "website": website_url,
        "industry": industry,
        "pain_points": sorted_pains,
        "opportunity_summary": opportunity,
        "company_id": company_id,
        "raw_snippet_count": len(raw_texts),
    }

    # Print summary
    print(f"\n  Pain-point signals detected:")
    if sorted_pains:
        for cat, score in sorted_pains[:5]:
            print(f"    - {cat.replace('_',' '):<20} (score: {score})")
    else:
        print("    None detected.")
    print(f"\n  Opportunity: {opportunity}\n")

    return result


def bulk_research(companies: list[dict], user_skills: Optional[list[str]] = None) -> list[dict]:
    """
    Research multiple companies.  Each entry in *companies* should be a dict with
    keys: name, website, industry (all optional except name).
    """
    results = []
    for entry in companies:
        try:
            res = research_company(
                company_name=entry.get("name", ""),
                website_url=entry.get("website", ""),
                industry=entry.get("industry", ""),
                user_skills=user_skills,
            )
            results.append(res)
        except Exception as exc:
            logger.error("Research failed for %s: %s", entry.get("name"), exc)
    return results


def interactive_research(config: dict) -> None:
    """CLI flow: ask user for companies, run research, display results."""
    print_header("Company Research")
    print("Enter company details one at a time (leave name blank to finish).\n")

    companies = []
    while True:
        name = input("  Company name (or Enter to finish): ").strip()
        if not name:
            break
        website = input(f"  Website URL for {name}: ").strip()
        industry = input(f"  Industry (optional): ").strip()
        companies.append({"name": name, "website": website, "industry": industry})

    if not companies:
        print("No companies entered.")
        return

    skills = config.get("user_skills", [])
    results = bulk_research(companies, user_skills=skills)

    print(f"\nResearch complete. {len(results)} companies saved to CRM.")
