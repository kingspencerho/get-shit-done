"""
Follow-up Automation Module
-----------------------------
* Generate thank-you / post-interview follow-up emails
* Schedule delayed follow-ups (stored in SQLite, dispatched on next run)
* Track interview pipeline stages and auto-prompt for next actions
* Remind about applications that have gone silent > N days
"""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from .config import CONFIG
from .database import (
    _connect,
    list_applications,
    update_application_status,
    log_activity,
)
from .outreach import draft_outreach_email, send_email
from .utils import print_header, confirm

logger = logging.getLogger("job_search.followup")

SCHEDULED_FILE = Path(CONFIG["crm_db_path"]).parent / "scheduled_followups.jsonl"

# Days after an interview with no update before we trigger a nudge
SILENCE_THRESHOLD_DAYS = 7


# ── Scheduled follow-up persistence ───────────────────────────────────────────

def schedule_followup(
    to_email: str,
    subject: str,
    body: str,
    send_after: datetime,
    app_id: Optional[int] = None,
) -> None:
    """Write a follow-up to the scheduled queue."""
    entry = {
        "to": to_email,
        "subject": subject,
        "body": body,
        "send_after": send_after.isoformat(),
        "app_id": app_id,
        "status": "pending",
        "created_at": datetime.utcnow().isoformat(),
    }
    with open(SCHEDULED_FILE, "a") as f:
        f.write(json.dumps(entry) + "\n")
    logger.info("Follow-up scheduled for %s: %s", send_after.strftime("%Y-%m-%d"), to_email)


def dispatch_scheduled_followups(config: dict) -> int:
    """
    Read the scheduled queue and send any items whose send_after has passed.
    Returns count of emails dispatched.
    """
    if not SCHEDULED_FILE.exists():
        return 0

    lines = SCHEDULED_FILE.read_text().splitlines()
    updated: list[str] = []
    sent_count = 0
    now = datetime.utcnow()

    for line in lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue

        if entry.get("status") != "pending":
            updated.append(line)
            continue

        send_after = datetime.fromisoformat(entry["send_after"])
        if now >= send_after:
            success = send_email(
                to_email=entry["to"],
                subject=entry["subject"],
                body=entry["body"],
                config=config,
            )
            entry["status"] = "sent" if success else "failed"
            entry["dispatched_at"] = now.isoformat()
            if success:
                sent_count += 1
                if entry.get("app_id"):
                    log_activity("application", entry["app_id"], "followup_sent", entry["subject"])
        updated.append(json.dumps(entry))

    SCHEDULED_FILE.write_text("\n".join(updated) + "\n")
    return sent_count


# ── Thank-you email builder ────────────────────────────────────────────────────

def generate_thank_you(
    contact_name: str,
    company_name: str,
    role: str,
    key_topics: list[str],
    config: dict,
) -> tuple[str, str]:
    """
    Generate a customised thank-you email.
    Returns (subject, body).
    """
    first_name = contact_name.split()[0] if contact_name else "there"
    skills_str = ", ".join(config.get("user_skills", [])) or "my background"

    recap_bullets = "\n".join(f"  • {t}" for t in key_topics) if key_topics else "  • [Add key discussion points]"

    subject = f"Thank you — {role} conversation at {company_name}"
    body = f"""\
Hi {first_name},

Thank you so much for taking the time to speak with me today about the {role} \
opportunity at {company_name}. I really enjoyed our conversation.

A few highlights that stood out to me:
{recap_bullets}

I left the conversation even more excited about the potential to contribute. \
My experience in {skills_str} aligns closely with the challenges you described, \
and I'm confident I could add meaningful value from day one.

Please don't hesitate to reach out if you have any follow-up questions. I look \
forward to hearing about next steps.

Best regards,
{config.get('user_name', 'Spencer')}
{config.get('user_handle', '@KingSpencerHo')}
"""
    return subject, body


# ── Silence detector ──────────────────────────────────────────────────────────

def check_silent_applications() -> list[dict]:
    """
    Return applications in 'interview' or 'applied' status that have had
    no update in more than SILENCE_THRESHOLD_DAYS days.
    """
    apps = list_applications()
    silent = []
    threshold = datetime.utcnow() - timedelta(days=SILENCE_THRESHOLD_DAYS)

    for app in apps:
        if app["status"] not in ("interview", "applied"):
            continue
        updated = datetime.fromisoformat(app["updated_at"]) if app["updated_at"] else None
        if updated and updated < threshold:
            silent.append(dict(app))

    return silent


# ── Interview tracker ──────────────────────────────────────────────────────────

def print_interview_tracker() -> None:
    """Display all applications in interview stage with action prompts."""
    print_header("Interview Tracker")
    apps = list_applications("interview")
    if not apps:
        print("  No active interview-stage applications.")
        return

    print(f"  {len(apps)} interview(s) active:\n")
    for app in apps:
        with _connect() as conn:
            company = conn.execute(
                "SELECT name FROM companies WHERE id=?", (app["company_id"],)
            ).fetchone()
        company_name = company["name"] if company else f"Company #{app['company_id']}"
        print(
            f"  [{app['id']}] {company_name} — {app['role']}\n"
            f"       Status: {app['status']}  |  Applied: {app['applied_date']}\n"
            f"       Updated: {app['updated_at']}\n"
        )


# ── Interactive flow ───────────────────────────────────────────────────────────

def interactive_followup(config: dict) -> None:
    """CLI entry for all follow-up tasks."""
    print_header("Follow-up Automation")

    choice = input(
        "  [1] Generate thank-you email\n"
        "  [2] Schedule delayed follow-up\n"
        "  [3] Dispatch pending scheduled follow-ups\n"
        "  [4] Check silent applications\n"
        "  [5] View interview tracker\n"
        "  Choose: "
    ).strip()

    if choice == "1":
        company = input("  Company name: ").strip()
        role = input("  Role: ").strip()
        interviewer = input("  Interviewer name: ").strip()
        email = input("  Interviewer email: ").strip()
        topics_raw = input(
            "  Key topics discussed (comma-separated): "
        ).strip()
        topics = [t.strip() for t in topics_raw.split(",") if t.strip()]

        subject, body = generate_thank_you(interviewer, company, role, topics, config)
        print(f"\n  --- Thank-you Email ---")
        print(f"  To     : {email}")
        print(f"  Subject: {subject}")
        print(body)

        if email and confirm("  Send now?"):
            send_email(email, subject, body, config)
        elif email and confirm("  Schedule for tomorrow morning (9am)?"):
            tomorrow = datetime.now().replace(hour=9, minute=0, second=0) + timedelta(days=1)
            schedule_followup(email, subject, body, tomorrow)
            print(f"  Scheduled for {tomorrow.strftime('%Y-%m-%d 09:00')}")

    elif choice == "2":
        to_email = input("  Recipient email: ").strip()
        company = input("  Company name: ").strip()
        contact_name = input("  Contact name: ").strip()
        pain_area = input("  Topic / pain area: ").strip()
        days = input("  Send in how many days? [default 3]: ").strip()
        delay = int(days) if days.isdigit() else 3

        contact_dict = {"name": contact_name, "email": to_email}
        subject, body = draft_outreach_email(
            contact=contact_dict,
            company_name=company,
            pain_area=pain_area,
            config=config,
            template_type="followup",
        )
        send_after = datetime.utcnow() + timedelta(days=delay)
        schedule_followup(to_email, subject, body, send_after)
        print(f"\n  Follow-up scheduled for {send_after.strftime('%Y-%m-%d')}.")

    elif choice == "3":
        count = dispatch_scheduled_followups(config)
        print(f"\n  Dispatched {count} scheduled follow-up(s).")

    elif choice == "4":
        silent = check_silent_applications()
        if not silent:
            print(f"  No applications silent for more than {SILENCE_THRESHOLD_DAYS} days.")
        else:
            print(f"\n  {len(silent)} silent application(s):\n")
            for app in silent:
                print(f"  App #{app['id']} — {app['role']} | Last update: {app['updated_at']}")
            if confirm("\n  Generate follow-up emails for all?"):
                for app in silent:
                    with _connect() as conn:
                        company = conn.execute(
                            "SELECT name FROM companies WHERE id=?",
                            (app["company_id"],),
                        ).fetchone()
                    company_name = company["name"] if company else "the company"
                    contact_dict = {"name": "Hiring Team", "email": ""}
                    subject, body = draft_outreach_email(
                        contact=contact_dict,
                        company_name=company_name,
                        pain_area="your application",
                        config=config,
                        template_type="followup",
                    )
                    print(f"\n  --- Follow-up for {company_name} ---")
                    print(body)

    elif choice == "5":
        print_interview_tracker()

    else:
        print("  Invalid choice.")
