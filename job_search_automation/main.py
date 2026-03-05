#!/usr/bin/env python3
"""
Job Search Automation Tool
===========================
Tailored for Spencer (@KingSpencerHo)

A modular, ethical, and comprehensive automation suite covering:
  - Company research & pain-point identification
  - Tailored proposal / strategy document generation
  - Direct outreach via email (with Hunter.io contact discovery)
  - LinkedIn message generation & Twitter networking
  - CRM tracking with quarterly check-in reminders
  - STAR-method interview response builder
  - Mock interview CLI simulator
  - Pre-interview research briefings
  - Thank-you email & follow-up scheduling

Usage:
    python main.py

Or from the repo root:
    python -m job_search_automation.main
"""

import sys
import logging
from pathlib import Path

# ── Ensure the package root is on the path when run directly ──────────────────
_HERE = Path(__file__).parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

from job_search_automation.modules.config import CONFIG, save_config, logger
from job_search_automation.modules.database import init_db, print_pipeline_summary
from job_search_automation.modules.utils import print_header, prompt_list, confirm

# Lazy imports — only load modules when selected (keeps startup fast)
def _company_research():
    from job_search_automation.modules.company_research import interactive_research
    interactive_research(CONFIG)

def _generate_doc():
    from job_search_automation.modules.document_generator import interactive_generate_doc
    interactive_generate_doc(CONFIG)

def _outreach():
    from job_search_automation.modules.outreach import interactive_outreach
    interactive_outreach(CONFIG)

def _networking_twitter():
    from job_search_automation.modules.networking import interactive_twitter
    interactive_twitter(CONFIG)

def _networking_linkedin():
    from job_search_automation.modules.networking import interactive_linkedin
    interactive_linkedin(CONFIG)

def _checkin_reminders():
    from job_search_automation.modules.networking import run_checkin_reminders
    run_checkin_reminders(CONFIG)

def _interview_prep():
    from job_search_automation.modules.interview_prep import interactive_interview_prep
    interactive_interview_prep(CONFIG)

def _mock_interview():
    from job_search_automation.modules.mock_interview import interactive_mock_interview
    interactive_mock_interview(CONFIG)

def _research_helper():
    from job_search_automation.modules.research_helper import interactive_research_helper
    interactive_research_helper(CONFIG)

def _followup():
    from job_search_automation.modules.followup import interactive_followup
    interactive_followup(CONFIG)

def _dispatch_scheduled():
    from job_search_automation.modules.followup import dispatch_scheduled_followups
    count = dispatch_scheduled_followups(CONFIG)
    print(f"  Dispatched {count} scheduled follow-up(s).")

def _crm_summary():
    from job_search_automation.modules.database import (
        list_companies, list_contacts, list_applications, print_pipeline_summary
    )
    print_header("CRM Summary")
    companies = list_companies()
    contacts = list_contacts()
    apps = list_applications()
    print(f"  Companies tracked : {len(companies)}")
    print(f"  Contacts saved    : {len(contacts)}")
    print(f"  Applications total: {len(apps)}")
    print_pipeline_summary()

def _update_profile():
    """Allow Spencer to update skills, industry, and other profile details."""
    print_header("Update Your Profile")
    name = input(f"  Your name [{CONFIG['user_name']}]: ").strip() or CONFIG["user_name"]
    handle = input(f"  Your handle [{CONFIG['user_handle']}]: ").strip() or CONFIG["user_handle"]
    industry = input(f"  Target industry [{CONFIG.get('user_industry','')}]: ").strip() or CONFIG.get("user_industry","")

    print(f"  Current skills: {', '.join(CONFIG.get('user_skills', [])) or 'none'}")
    raw = input("  Enter your skills (comma-separated, or Enter to keep current): ").strip()
    skills = [s.strip() for s in raw.split(",") if s.strip()] if raw else CONFIG.get("user_skills", [])

    CONFIG.update({
        "user_name": name,
        "user_handle": handle,
        "user_industry": industry,
        "user_skills": skills,
    })
    save_config(CONFIG)
    print(f"\n  Profile saved. Hello, {name}!")


# ── Menu definition ────────────────────────────────────────────────────────────

MENU_ITEMS = [
    # (label, handler)
    ("── JOB SEARCH STRATEGIES ──────────────────────────────", None),
    ("Research target companies (pain-point analysis)",         _company_research),
    ("Generate tailored proposal / strategy document",          _generate_doc),
    ("Direct email outreach (draft + send)",                    _outreach),
    ("LinkedIn message generator",                              _networking_linkedin),
    ("Twitter / X networking & content",                        _networking_twitter),
    ("Quarterly check-in reminders (CRM)",                      _checkin_reminders),

    ("── INTERVIEW PREPARATION ──────────────────────────────", None),
    ("Build STAR-method response / study guide",                _interview_prep),
    ("Run mock interview simulator",                            _mock_interview),
    ("Pre-interview research briefing",                         _research_helper),
    ("Generate thank-you / follow-up emails",                   _followup),

    ("── UTILITIES ──────────────────────────────────────────", None),
    ("Dispatch scheduled follow-ups",                           _dispatch_scheduled),
    ("View CRM & application pipeline summary",                 _crm_summary),
    ("Update your profile (name, skills, industry)",            _update_profile),
]


def _print_menu() -> None:
    print_header(f"Job Search Automation  |  Spencer (@KingSpencerHo)")
    option_num = 0
    for label, handler in MENU_ITEMS:
        if handler is None:
            print(f"\n  {label}")
        else:
            option_num += 1
            print(f"  [{option_num:>2}] {label}")
    print(f"\n  [ 0] Exit\n")


def main() -> None:
    # Initialise database on first run
    init_db()

    # First-run profile setup
    if not CONFIG.get("user_skills") and not CONFIG.get("user_industry"):
        print_header("Welcome, Spencer! Let's set up your profile.")
        raw = input("  Your key skills (comma-separated, e.g. product management, python): ").strip()
        CONFIG["user_skills"] = [s.strip() for s in raw.split(",") if s.strip()]
        CONFIG["user_industry"] = input("  Target industry (or Enter to keep flexible): ").strip()
        save_config(CONFIG)
        print("\n  Profile saved. You can update it anytime from the menu.\n")

    # Auto-dispatch any pending scheduled follow-ups on each startup
    try:
        from job_search_automation.modules.followup import dispatch_scheduled_followups
        auto_sent = dispatch_scheduled_followups(CONFIG)
        if auto_sent:
            print(f"  [Auto] Dispatched {auto_sent} scheduled follow-up(s).\n")
    except Exception:
        pass

    while True:
        _print_menu()

        choice = input("  Select an option: ").strip()
        if choice == "0":
            print("\n  Goodbye, Spencer. Get shit done!\n")
            break

        # Map choice number to handler
        option_num = 0
        selected_handler = None
        for label, handler in MENU_ITEMS:
            if handler is None:
                continue
            option_num += 1
            if str(option_num) == choice:
                selected_handler = handler
                break

        if selected_handler is None:
            print("  Invalid option. Please try again.")
            continue

        try:
            selected_handler()
        except KeyboardInterrupt:
            print("\n\n  Interrupted. Returning to menu...")
        except Exception as exc:
            logger.exception("Unhandled error in menu handler: %s", exc)
            print(f"\n  Error: {exc}\n  (See logs/ for details. Returning to menu.)")


if __name__ == "__main__":
    main()
