"""
Networking Automation Module
-----------------------------
* Twitter/X integration via Tweepy:
    - Schedule posts about your job search journey / expertise
    - Follow industry leaders in a target list
    - Monitor keywords and surface reply opportunities
* LinkedIn guidance (note: LinkedIn blocks automated access; this module
  provides guided manual workflows + template generation instead of
  direct scraping to stay within ToS)
* CRM check-in reminders for contacts due for a quarterly follow-up

Ethical guidelines:
  - Rate-limited to stay well within Twitter API free-tier limits
  - No auto-DMs to strangers (spam)
  - No credential harvesting
  - LinkedIn section is template-only, no scraping
"""

import logging
import time
from datetime import datetime
from typing import Optional

from .config import CONFIG
from .database import contacts_due_for_checkin, update_contact_checkin, log_activity
from .utils import print_header, confirm

logger = logging.getLogger("job_search.networking")


# ── Twitter / X helpers ────────────────────────────────────────────────────────

def _get_tweepy_client():
    """Return an authenticated Tweepy Client (v2) or None."""
    try:
        import tweepy
    except ImportError:
        logger.warning("tweepy not installed. Run: pip install tweepy")
        return None

    api_key    = CONFIG.get("twitter_api_key", "")
    api_secret = CONFIG.get("twitter_api_secret", "")
    access_tok = CONFIG.get("twitter_access_token", "")
    access_sec = CONFIG.get("twitter_access_secret", "")

    if not all([api_key, api_secret, access_tok, access_sec]):
        logger.warning("Twitter API credentials not fully configured.")
        return None

    try:
        client = tweepy.Client(
            consumer_key=api_key,
            consumer_secret=api_secret,
            access_token=access_tok,
            access_token_secret=access_sec,
        )
        return client
    except Exception as exc:
        logger.error("Tweepy init error: %s", exc)
        return None


def post_tweet(text: str, dry_run: bool = True) -> bool:
    """Post a tweet. Returns True on success."""
    if len(text) > 280:
        logger.error("Tweet too long (%d chars)", len(text))
        return False

    if dry_run:
        print(f"\n  [DRY RUN] Would post:\n    {text}\n")
        return True

    client = _get_tweepy_client()
    if client is None:
        return False

    try:
        client.create_tweet(text=text)
        logger.info("Tweet posted: %s", text[:60])
        return True
    except Exception as exc:
        logger.error("Tweet failed: %s", exc)
        return False


def follow_user(username: str, dry_run: bool = True) -> bool:
    """Follow a Twitter user by @handle. Returns True on success."""
    if dry_run:
        print(f"  [DRY RUN] Would follow: @{username}")
        return True

    client = _get_tweepy_client()
    if client is None:
        return False

    try:
        # Look up user id first
        user = client.get_user(username=username)
        if user.data is None:
            logger.warning("User not found: %s", username)
            return False
        me = client.get_me()
        client.follow_user(target_user_id=user.data.id, id=me.data.id)
        logger.info("Followed @%s", username)
        return True
    except Exception as exc:
        logger.error("Follow error for @%s: %s", username, exc)
        return False


def search_engagement_opportunities(keyword: str, max_results: int = 10) -> list[dict]:
    """
    Search recent tweets for *keyword* and return engagement candidates
    (posts with relatively low replies — easier to stand out).
    """
    client = _get_tweepy_client()
    if client is None:
        return []

    try:
        response = client.search_recent_tweets(
            query=f"{keyword} -is:retweet lang:en",
            max_results=min(max_results, 100),
            tweet_fields=["public_metrics", "author_id", "created_at"],
        )
        if not response.data:
            return []

        results = []
        for tweet in response.data:
            metrics = tweet.public_metrics or {}
            # Prefer tweets with engagement but not flooded with replies
            results.append({
                "id": tweet.id,
                "text": tweet.text[:120],
                "author_id": tweet.author_id,
                "likes": metrics.get("like_count", 0),
                "replies": metrics.get("reply_count", 0),
                "retweets": metrics.get("retweet_count", 0),
            })

        # Sort: high likes, low replies (easiest to stand out)
        results.sort(key=lambda x: (x["likes"] - x["replies"] * 3), reverse=True)
        return results[:max_results]
    except Exception as exc:
        logger.error("Twitter search error: %s", exc)
        return []


# ── LinkedIn template generators ───────────────────────────────────────────────

LINKEDIN_CONNECTION_TEMPLATE = """\
Hi {first_name},

I came across your profile while researching {company_name} and was impressed \
by your work in {domain}. I'm currently exploring opportunities in {industry} \
and would love to connect — even just to exchange ideas.

Best,
{sender_name}
"""

LINKEDIN_INMAIL_TEMPLATE = """\
Hi {first_name},

I've been following {company_name}'s growth in {industry} and I have some ideas \
around {pain_area} that I think could create real value for your team.

I'd love to share a brief proposal — would a 15-minute call work for you?

{sender_name} ({sender_handle})
"""


def generate_linkedin_message(
    contact_name: str,
    company_name: str,
    industry: str,
    pain_area: str,
    config: dict,
    message_type: str = "connection",
) -> str:
    """Return a ready-to-paste LinkedIn message string."""
    first_name = contact_name.split()[0] if contact_name else "there"
    kwargs = dict(
        first_name=first_name,
        company_name=company_name,
        industry=industry,
        domain=industry,
        pain_area=pain_area.replace("_", " "),
        sender_name=config.get("user_name", "Spencer"),
        sender_handle=config.get("user_handle", "@KingSpencerHo"),
    )
    template = (
        LINKEDIN_CONNECTION_TEMPLATE if message_type == "connection"
        else LINKEDIN_INMAIL_TEMPLATE
    )
    try:
        return template.format(**kwargs)
    except KeyError:
        return template


# ── CRM check-in reminders ─────────────────────────────────────────────────────

def run_checkin_reminders(config: dict) -> None:
    """
    Print a list of contacts due for a quarterly check-in and optionally
    generate outreach templates for each.
    """
    print_header("Quarterly Check-in Reminders")
    due = contacts_due_for_checkin()

    if not due:
        print("  No contacts due for check-in. Great job staying in touch!")
        return

    print(f"  {len(due)} contact(s) due for check-in:\n")
    for c in due:
        print(f"    - {c['name']} ({c['email'] or 'no email'}) | Due: {c['next_checkin']}")

    if confirm("\n  Generate check-in email templates for all?"):
        from .outreach import draft_outreach_email, send_email
        for c in due:
            contact_dict = {
                "name": c["name"],
                "email": c["email"] or "",
                "title": c["title"] or "",
            }
            subject, body = draft_outreach_email(
                contact=contact_dict,
                company_name="[their company]",
                pain_area="staying in touch",
                config=config,
                template_type="followup",
            )
            print(f"\n  --- Check-in for {c['name']} ---")
            print(f"  Subject: {subject}")
            print(body)

            if c["email"] and confirm(f"  Send this to {c['email']}?"):
                send_email(c["email"], subject, body, config)
                update_contact_checkin(c["id"])
                log_activity("contact", c["id"], "checkin_email", subject)


# ── Twitter engagement queue ───────────────────────────────────────────────────

CONTENT_IDEAS = [
    "Sharing a lesson I learned about {industry} this week: {insight}",
    "Hot take on {industry}: {take}",
    "Three things I wish I knew earlier in my career: {points}",
    "What problem in {industry} keeps you up at night? I'd love to hear your thoughts.",
    "Currently exploring opportunities in {industry}. If you're hiring or know someone who is, I'd love to connect.",
]


def interactive_twitter(config: dict) -> None:
    """CLI flow for Twitter networking tasks."""
    print_header("Twitter / X Networking")

    action = input(
        "  [1] Post a tweet\n"
        "  [2] Follow industry leaders\n"
        "  [3] Find engagement opportunities\n"
        "  [4] Generate content ideas\n"
        "  Choose: "
    ).strip()

    dry_run = not confirm("  Use real Twitter API? (No = dry run)")

    if action == "1":
        text = input("  Tweet text (max 280 chars): ").strip()
        post_tweet(text, dry_run=dry_run)

    elif action == "2":
        raw = input("  Twitter handles to follow (comma-separated, no @): ").strip()
        handles = [h.strip().lstrip("@") for h in raw.split(",") if h.strip()]
        for handle in handles:
            follow_user(handle, dry_run=dry_run)
            time.sleep(2)

    elif action == "3":
        keyword = input("  Search keyword/topic: ").strip()
        results = search_engagement_opportunities(keyword)
        if results:
            print(f"\n  Top engagement opportunities for '{keyword}':")
            for r in results:
                print(f"    [{r['likes']} likes | {r['replies']} replies] {r['text']}")
        else:
            print("  No results (Twitter API may not be configured).")

    elif action == "4":
        industry = config.get("user_industry") or input("  Your industry: ").strip()
        print("\n  Content ideas:")
        for idea in CONTENT_IDEAS:
            print(f"    - {idea.replace('{industry}', industry)}")


def interactive_linkedin(config: dict) -> None:
    """CLI flow for LinkedIn message generation."""
    print_header("LinkedIn Message Generator")

    msg_type = input("  [1] Connection request  [2] InMail  (default 1): ").strip() or "1"
    type_map = {"1": "connection", "2": "inmail"}
    msg_type_key = type_map.get(msg_type, "connection")

    contact_name = input("  Contact name: ").strip()
    company_name = input("  Company name: ").strip()
    industry = input("  Industry: ").strip()
    pain_area = input("  Pain area or topic (e.g. scaling, operations): ").strip()

    msg = generate_linkedin_message(
        contact_name=contact_name,
        company_name=company_name,
        industry=industry,
        pain_area=pain_area,
        config=config,
        message_type=msg_type_key,
    )

    print("\n  --- Generated LinkedIn Message ---")
    print(msg)
    print("  (Copy and paste this into LinkedIn manually.)")
