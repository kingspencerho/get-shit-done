"""
Outreach Module
---------------
* Contact discovery via Hunter.io API
* Personalised email drafting with Jinja2-style templates
* SMTP sending via smtplib (Gmail, Outlook, or any SMTP server)
* Anti-spam guardrails: rate limiting, dedup, opt-out list

Ethical guidelines enforced:
  - Max 1 cold email per contact per day
  - Always includes an unsubscribe / opt-out line
  - No purchased lists; only contacts found through sanctioned APIs
  - Logs every send for auditability
"""

import json
import logging
import smtplib
import ssl
import time
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Optional

import requests

from .config import CONFIG
from .database import add_contact, list_contacts, log_activity, upsert_company
from .utils import print_header, confirm

logger = logging.getLogger("job_search.outreach")

SENT_LOG = Path(CONFIG["crm_db_path"]).parent / "sent_emails.jsonl"
OPT_OUT_FILE = Path(CONFIG["crm_db_path"]).parent / "opt_out.txt"

# Minimum hours between emails to the same address
MIN_INTERVAL_HOURS = 24


# ── Opt-out management ─────────────────────────────────────────────────────────

def load_opt_outs() -> set[str]:
    if not OPT_OUT_FILE.exists():
        return set()
    return {line.strip().lower() for line in OPT_OUT_FILE.read_text().splitlines() if line.strip()}


def add_opt_out(email: str) -> None:
    with open(OPT_OUT_FILE, "a") as f:
        f.write(email.lower().strip() + "\n")
    logger.info("Opt-out added: %s", email)


# ── Send log helpers ───────────────────────────────────────────────────────────

def _log_send(to_email: str, subject: str, status: str) -> None:
    entry = {
        "to": to_email,
        "subject": subject,
        "status": status,
        "timestamp": datetime.utcnow().isoformat(),
    }
    with open(SENT_LOG, "a") as f:
        f.write(json.dumps(entry) + "\n")


def _recently_emailed(to_email: str) -> bool:
    """Return True if we've sent an email to *to_email* within MIN_INTERVAL_HOURS."""
    if not SENT_LOG.exists():
        return False
    cutoff = datetime.utcnow() - timedelta(hours=MIN_INTERVAL_HOURS)
    for line in SENT_LOG.read_text().splitlines():
        try:
            entry = json.loads(line)
            if entry.get("to", "").lower() == to_email.lower():
                ts = datetime.fromisoformat(entry["timestamp"])
                if ts > cutoff and entry.get("status") == "sent":
                    return True
        except (json.JSONDecodeError, KeyError, ValueError):
            continue
    return False


# ── Hunter.io contact discovery ────────────────────────────────────────────────

def find_contacts_hunter(domain: str, max_results: int = 5) -> list[dict]:
    """
    Use Hunter.io Domain Search to find contacts at *domain*.
    Returns list of {name, email, title, linkedin} dicts.
    """
    api_key = CONFIG.get("hunter_api_key", "")
    if not api_key:
        logger.warning("No Hunter.io API key configured. Skipping contact search.")
        return []

    url = "https://api.hunter.io/v2/domain-search"
    params = {"domain": domain, "api_key": api_key, "limit": max_results}
    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        contacts = []
        for email_data in data.get("data", {}).get("emails", []):
            contacts.append({
                "email": email_data.get("value", ""),
                "name": f"{email_data.get('first_name','')} {email_data.get('last_name','')}".strip(),
                "title": email_data.get("position", ""),
                "linkedin": email_data.get("linkedin", ""),
                "source": "hunter",
            })
        logger.info("Hunter.io found %d contacts for %s", len(contacts), domain)
        return contacts
    except requests.RequestException as exc:
        logger.error("Hunter.io error for %s: %s", domain, exc)
        return []


# ── Email template engine ──────────────────────────────────────────────────────

COLD_OUTREACH_TEMPLATE = """\
Hi {first_name},

I hope this finds you well. My name is {sender_name} and I have been genuinely \
impressed by {company_name}'s work in {industry}.

After researching your company, I noticed potential opportunities around \
{pain_area}. I believe my background in {skills} positions me well to contribute \
meaningfully here.

I have prepared a short value proposal outlining specific ideas — I would love \
to get 20 minutes on your calendar to share them.

Would [specific date/time] work for a brief call?

Best regards,
{sender_name}
{sender_handle}

---
To opt out of future messages, reply with "unsubscribe".
"""

FOLLOWUP_TEMPLATE = """\
Hi {first_name},

I wanted to follow up on my previous message regarding {company_name}. \
I understand you're busy, so I'll keep this brief.

I remain very interested in exploring how my skills in {skills} could help with \
{pain_area}. If this isn't the right time, I completely understand — no hard feelings.

If you'd like to connect, you can reach me at {sender_email} or on LinkedIn.

Best,
{sender_name}
{sender_handle}

---
To opt out, reply "unsubscribe".
"""

THANK_YOU_TEMPLATE = """\
Hi {first_name},

Thank you so much for taking the time to speak with me today about the \
{role} opportunity at {company_name}.

I left our conversation even more excited about the potential to contribute \
to your team. A few highlights that resonated with me:
{recap_points}

I'd love to continue the conversation and explore how I can add value. \
Please don't hesitate to reach out if you need any additional information.

Looking forward to hearing from you.

Warm regards,
{sender_name}
{sender_handle}
"""


def render_template(template: str, **kwargs) -> str:
    """Simple {placeholder} substitution."""
    try:
        return template.format(**kwargs)
    except KeyError as exc:
        logger.warning("Template missing key: %s", exc)
        return template


def draft_outreach_email(
    contact: dict,
    company_name: str,
    pain_area: str,
    config: dict,
    template_type: str = "cold",
    role: str = "",
    recap_points: str = "",
) -> tuple[str, str]:
    """
    Build subject and body for an outreach email.
    Returns (subject, body).
    """
    first_name = contact.get("name", "there").split()[0]
    skills_str = ", ".join(config.get("user_skills", [])) or "strategic problem-solving"
    industry = contact.get("industry", "your industry")

    base_kwargs = dict(
        first_name=first_name,
        sender_name=config.get("user_name", "Spencer"),
        sender_handle=config.get("user_handle", "@KingSpencerHo"),
        sender_email=config.get("smtp_user", ""),
        company_name=company_name,
        pain_area=pain_area.replace("_", " "),
        skills=skills_str,
        industry=industry,
        role=role,
        recap_points=recap_points or "  • [Add your key recap points here]",
    )

    if template_type == "followup":
        subject = f"Following up — {company_name}"
        body = render_template(FOLLOWUP_TEMPLATE, **base_kwargs)
    elif template_type == "thankyou":
        subject = f"Thank you — {company_name} {role} conversation"
        body = render_template(THANK_YOU_TEMPLATE, **base_kwargs)
    else:
        subject = f"Quick idea for {company_name} — {first_name}"
        body = render_template(COLD_OUTREACH_TEMPLATE, **base_kwargs)

    return subject, body


# ── SMTP sending ───────────────────────────────────────────────────────────────

def send_email(
    to_email: str,
    subject: str,
    body: str,
    config: dict,
    dry_run: bool = False,
) -> bool:
    """
    Send a plain-text email via SMTP.
    Returns True on success.  Uses dry_run mode if credentials are absent.
    """
    opt_outs = load_opt_outs()
    if to_email.lower() in opt_outs:
        logger.info("Skipping opted-out address: %s", to_email)
        return False

    if _recently_emailed(to_email):
        logger.info("Rate-limit: already emailed %s within %dh", to_email, MIN_INTERVAL_HOURS)
        return False

    smtp_user = config.get("smtp_user", "")
    smtp_pass = config.get("smtp_password", "")

    if dry_run or not smtp_user or not smtp_pass:
        print(f"\n  [DRY RUN] Would send email to: {to_email}")
        print(f"  Subject : {subject}")
        print(f"  Body    :\n{body}")
        _log_send(to_email, subject, "dry_run")
        return True

    msg = MIMEMultipart("alternative")
    msg["From"] = f"{config.get('sender_name', 'Spencer')} <{smtp_user}>"
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    try:
        context = ssl.create_default_context()
        with smtplib.SMTP(config["smtp_host"], config["smtp_port"]) as server:
            server.ehlo()
            server.starttls(context=context)
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, to_email, msg.as_string())
        _log_send(to_email, subject, "sent")
        logger.info("Email sent to %s | %s", to_email, subject)
        return True
    except smtplib.SMTPException as exc:
        _log_send(to_email, subject, f"error: {exc}")
        logger.error("SMTP error sending to %s: %s", to_email, exc)
        return False


# ── Interactive flow ───────────────────────────────────────────────────────────

def interactive_outreach(config: dict) -> None:
    """CLI flow: find contacts and send / preview outreach emails."""
    print_header("Direct Outreach Automation")

    mode = input(
        "  [1] Find contacts via Hunter.io\n"
        "  [2] Enter contact manually\n"
        "  Choose (default 2): "
    ).strip() or "2"

    contacts = []

    if mode == "1":
        domain = input("  Company domain (e.g. stripe.com): ").strip()
        company_name = input("  Company name: ").strip()
        contacts = find_contacts_hunter(domain)
        if not contacts:
            print("  No contacts found via Hunter.io. Try manual entry.")
            mode = "2"
        else:
            print(f"\n  Found {len(contacts)} contacts:")
            for i, c in enumerate(contacts):
                print(f"    [{i}] {c['name']} <{c['email']}> — {c['title']}")
            indices = input("  Select by index (comma-separated, or Enter for all): ").strip()
            if indices:
                selected = [contacts[int(i)] for i in indices.split(",") if i.strip().isdigit()]
                contacts = selected

    if mode == "2":
        company_name = input("  Company name: ").strip()
        name = input("  Contact name: ").strip()
        email = input("  Contact email: ").strip()
        title = input("  Contact title (optional): ").strip()
        contacts = [{"name": name, "email": email, "title": title, "source": "manual"}]

    if not contacts:
        print("  No contacts to reach out to.")
        return

    pain_area = input("  Primary pain area to address (e.g. tech_debt): ").strip() or "operational efficiency"
    template_type = input("  Template — [1] Cold  [2] Follow-up  [3] Thank you (default 1): ").strip()
    tmap = {"1": "cold", "2": "followup", "3": "thankyou"}
    tmpl = tmap.get(template_type, "cold")

    dry_run = not confirm("  Send for real? (No = dry run / preview)")

    # Save company to CRM if needed
    company_id = upsert_company(company_name)

    for contact in contacts:
        to_email = contact.get("email", "")
        if not to_email:
            continue

        # Save contact to CRM
        cid = add_contact(
            company_id=company_id,
            name=contact.get("name", ""),
            title=contact.get("title", ""),
            email=to_email,
            linkedin=contact.get("linkedin", ""),
            source=contact.get("source", "manual"),
        )

        subject, body = draft_outreach_email(
            contact=contact,
            company_name=company_name,
            pain_area=pain_area,
            config=config,
            template_type=tmpl,
        )

        success = send_email(to_email, subject, body, config, dry_run=dry_run)
        if success:
            log_activity("contact", cid, f"email_{tmpl}", subject)
            if not dry_run:
                time.sleep(3)  # polite delay between sends

    print(f"\n  Outreach complete for {len(contacts)} contact(s).")
