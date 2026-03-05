"""
Interview Preparation Module
-----------------------------
* STAR-method response generator for any interview question
* Weakness-to-strength pivot templates
* Curated question bank covering behavioural, situational, and technical themes
* Export responses to DOCX / plain text for study

STAR = Situation | Task | Action | Result
"""

import json
import logging
import random
from pathlib import Path
from typing import Optional

from .config import CONFIG
from .utils import print_header

logger = logging.getLogger("job_search.interview_prep")

# ── Built-in question bank ─────────────────────────────────────────────────────

DEFAULT_QUESTIONS: dict[str, list[str]] = {
    "behavioural": [
        "Tell me about a time you dealt with a difficult team member.",
        "Describe a project you led from scratch. What was the outcome?",
        "Give an example of a time you missed a deadline. How did you handle it?",
        "Tell me about a time you had to persuade someone to change their mind.",
        "Describe a situation where you had to work with limited resources.",
        "Tell me about a time you received critical feedback. How did you respond?",
        "Give an example of a goal you set and how you achieved it.",
        "Describe a time you had to learn something new quickly.",
    ],
    "situational": [
        "How would you handle two high-priority projects with conflicting deadlines?",
        "If you disagreed with your manager's decision, what would you do?",
        "How would you approach joining a team mid-project?",
        "What would you do if a colleague wasn't pulling their weight?",
        "How would you handle a client who is unhappy with your work?",
    ],
    "strengths_weaknesses": [
        "What is your greatest strength?",
        "What is your greatest weakness?",
        "How do others describe you?",
        "What sets you apart from other candidates?",
    ],
    "motivation": [
        "Why do you want to work at this company?",
        "Where do you see yourself in five years?",
        "What motivates you?",
        "Why are you leaving your current role?",
    ],
    "technical_general": [
        "Walk me through how you approach solving a complex problem.",
        "How do you stay up to date in your field?",
        "Describe your experience managing competing priorities.",
        "How do you measure success in your role?",
    ],
}

# ── Weakness-to-strength pivot library ────────────────────────────────────────

WEAKNESS_PIVOTS: dict[str, dict] = {
    "perfectionism": {
        "weakness_framing": "I have historically held myself to very high standards, which sometimes slowed delivery.",
        "pivot": "I've learned to distinguish between 'good enough to ship' and 'needs more polish', using time-boxing and defined acceptance criteria to keep momentum without sacrificing quality.",
        "result": "This balance has helped my teams ship faster while maintaining standards my stakeholders trust.",
    },
    "public_speaking": {
        "weakness_framing": "Early in my career, I was uncomfortable presenting to large groups.",
        "pivot": "I proactively joined Toastmasters and volunteered to lead all-hands updates. I reframed nervousness as excitement.",
        "result": "I now regularly present to senior leadership and receive positive feedback on clarity and conviction.",
    },
    "delegation": {
        "weakness_framing": "I used to take on too much personally because I wanted to ensure quality.",
        "pivot": "I realised this was blocking team growth. I developed clear briefing templates and check-in rhythms that let me delegate with confidence.",
        "result": "My team's output capacity doubled and several team members were promoted after taking ownership of key workstreams.",
    },
    "impatience": {
        "weakness_framing": "I'm energised by progress and can become frustrated when things move slowly.",
        "pivot": "I channelled that energy into identifying blockers proactively and building alignment processes that accelerate decision-making.",
        "result": "Projects I managed consistently moved faster than baseline while maintaining stakeholder buy-in.",
    },
    "saying_no": {
        "weakness_framing": "I used to struggle to decline requests, which led to overcommitment.",
        "pivot": "I learned to evaluate requests against strategic priorities and communicate trade-offs transparently, offering alternative paths when I had to decline.",
        "result": "This built trust with stakeholders — they now see my 'yes' as meaningful because my 'no' is well-reasoned.",
    },
}


# ── STAR response generator ────────────────────────────────────────────────────

STAR_PROMPTS = {
    "situation": "Describe the context: What was the situation? (2–3 sentences)",
    "task": "What was your specific responsibility or challenge? (1–2 sentences)",
    "action": "What steps did YOU take? (3–5 concrete actions, starting with 'I')",
    "result": "What was the outcome? Include numbers/metrics if possible. (2–3 sentences)",
}


def build_star_response(
    question: str,
    situation: str = "",
    task: str = "",
    action: str = "",
    result: str = "",
    interactive: bool = True,
) -> dict:
    """
    Build a STAR response dict.  If *interactive* is True and fields are
    empty, prompt the user for each component.
    """
    if interactive:
        print(f"\n  Question: {question}\n")
        print("  Let's build your STAR response:\n")
        if not situation:
            situation = input(f"  SITUATION — {STAR_PROMPTS['situation']}\n  > ").strip()
        if not task:
            task = input(f"\n  TASK — {STAR_PROMPTS['task']}\n  > ").strip()
        if not action:
            action = input(f"\n  ACTION — {STAR_PROMPTS['action']}\n  > ").strip()
        if not result:
            result = input(f"\n  RESULT — {STAR_PROMPTS['result']}\n  > ").strip()

    response = {
        "question": question,
        "situation": situation,
        "task": task,
        "action": action,
        "result": result,
    }

    formatted = (
        f"**Situation:** {situation}\n\n"
        f"**Task:** {task}\n\n"
        f"**Action:** {action}\n\n"
        f"**Result:** {result}"
    )
    response["formatted"] = formatted
    return response


def generate_weakness_pivot(weakness_key: str, config: dict) -> str:
    """
    Return a formatted weakness-to-strength pivot for a known weakness key,
    or a generic template if key not found.
    """
    pivot_data = WEAKNESS_PIVOTS.get(weakness_key)
    if not pivot_data:
        return (
            f"One area I've been actively developing is {weakness_key.replace('_',' ')}. "
            f"I noticed it was limiting me, so I [specific action you took]. "
            f"As a result, [measurable improvement]."
        )
    return (
        f"{pivot_data['weakness_framing']} "
        f"{pivot_data['pivot']} "
        f"{pivot_data['result']}"
    )


# ── Study guide builder ────────────────────────────────────────────────────────

def build_study_guide(
    config: dict,
    company_name: str = "",
    role: str = "",
    custom_questions: Optional[list[str]] = None,
) -> list[dict]:
    """
    Build a personalised study guide: STAR responses for a mix of questions.
    Returns list of response dicts.
    """
    print_header("Build Interview Study Guide")

    questions: list[str] = []
    # Pull from each category
    for category, qs in DEFAULT_QUESTIONS.items():
        questions.extend(random.sample(qs, min(2, len(qs))))
    if custom_questions:
        questions = custom_questions + questions

    print(f"  Building STAR responses for {len(questions)} questions")
    if company_name:
        print(f"  Company: {company_name}  |  Role: {role}")
    print()

    responses = []
    for q in questions:
        print(f"\n  --- Question ---")
        resp = build_star_response(q, interactive=True)
        responses.append(resp)
        save = input("\n  Save this response? [Y/n]: ").strip().lower()
        if save not in ("n", "no"):
            _save_response_to_file(resp, company_name, role)

    return responses


def _save_response_to_file(response: dict, company_name: str, role: str) -> None:
    """Append a STAR response to the study guide text file."""
    study_dir = Path(CONFIG["docs_output_dir"])
    study_dir.mkdir(parents=True, exist_ok=True)
    filename = study_dir / "interview_study_guide.txt"

    with open(filename, "a") as f:
        f.write(f"\n{'='*60}\n")
        if company_name:
            f.write(f"Company: {company_name}  |  Role: {role}\n")
        f.write(f"Question: {response['question']}\n\n")
        f.write(response["formatted"])
        f.write("\n")

    print(f"  Saved to {filename}")


# ── Quick question drill ───────────────────────────────────────────────────────

def quick_drill(category: Optional[str] = None) -> None:
    """Flash-card style: show question, user thinks of answer, then move on."""
    print_header("Quick Question Drill")

    if category and category in DEFAULT_QUESTIONS:
        pool = DEFAULT_QUESTIONS[category]
    else:
        pool = [q for qs in DEFAULT_QUESTIONS.values() for q in qs]

    random.shuffle(pool)
    print(f"  {len(pool)} questions loaded. Press Enter after each to continue, 'q' to quit.\n")

    for i, q in enumerate(pool, 1):
        print(f"  [{i}/{len(pool)}] {q}")
        ans = input("  (Think of your answer, then press Enter / 'q' to quit): ").strip()
        if ans.lower() == "q":
            break

    print("\n  Drill complete. Keep practising!")


# ── Interactive flow ───────────────────────────────────────────────────────────

def interactive_interview_prep(config: dict) -> None:
    """Main CLI entry for interview preparation."""
    print_header("Interview Preparation")

    choice = input(
        "  [1] Build STAR response for a question\n"
        "  [2] Weakness-to-strength pivot\n"
        "  [3] Build full study guide\n"
        "  [4] Quick question drill\n"
        "  Choose: "
    ).strip()

    if choice == "1":
        q = input("  Enter the interview question: ").strip()
        resp = build_star_response(q, interactive=True)
        print("\n  --- Your STAR Response ---")
        print(resp["formatted"])
        company = input("\n  Company name (for saving, or Enter to skip): ").strip()
        if company:
            role = input("  Role: ").strip()
            _save_response_to_file(resp, company, role)

    elif choice == "2":
        print("  Available weakness keys:")
        for key in WEAKNESS_PIVOTS:
            print(f"    - {key}")
        key = input("  Choose a weakness key (or type your own): ").strip()
        pivot = generate_weakness_pivot(key, config)
        print(f"\n  --- Pivot Response ---\n  {pivot}\n")

    elif choice == "3":
        company = input("  Target company (optional): ").strip()
        role = input("  Target role (optional): ").strip()
        extra_q = input("  Extra custom questions (comma-separated, or Enter to skip): ").strip()
        customs = [q.strip() for q in extra_q.split(",") if q.strip()] if extra_q else None
        build_study_guide(config, company_name=company, role=role, custom_questions=customs)

    elif choice == "4":
        print("  Categories: " + ", ".join(DEFAULT_QUESTIONS.keys()))
        cat = input("  Choose a category (or Enter for all): ").strip() or None
        quick_drill(cat)
    else:
        print("  Invalid choice.")
