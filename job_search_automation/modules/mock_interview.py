"""
Mock Interview Simulator Module
---------------------------------
A terminal-based (CLI) mock interview simulator with:
  * Randomised question selection by category or full mix
  * Timed response windows (optional)
  * Energy / confidence check-ins between questions
  * Post-session feedback rubric (self-scored)
  * Session log saved to disk for review

Optional Streamlit web UI: run  `streamlit run mock_interview_app.py`
(a stub is generated in the data directory if Streamlit is available)
"""

import logging
import random
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from .config import CONFIG
from .interview_prep import DEFAULT_QUESTIONS
from .utils import print_header

logger = logging.getLogger("job_search.mock_interview")

SESSION_LOG_DIR = Path(CONFIG["docs_output_dir"])
SESSION_LOG_DIR.mkdir(parents=True, exist_ok=True)

# ── Rubric ─────────────────────────────────────────────────────────────────────

RUBRIC_CRITERIA = [
    ("clarity",      "Was your answer clear and easy to follow?"),
    ("relevance",    "Did your answer directly address the question?"),
    ("specificity",  "Did you use concrete examples / data?"),
    ("conciseness",  "Was your answer the right length (not too long/short)?"),
    ("confidence",   "Did you sound confident and composed?"),
]

ENERGY_PROMPTS = [
    "Energy check — how are you feeling right now? (1=low, 5=high): ",
    "Confidence check — how confident do you feel mid-session? (1-5): ",
    "Focus check — are you in the zone? (1=distracted, 5=locked in): ",
]

ENCOURAGEMENT = [
    "Great — keep that energy up!",
    "You're doing well. Stay present.",
    "Remember: each answer is a fresh start.",
    "Breathe. You've prepared for this.",
    "You've got this, Spencer. Trust your experience.",
]


# ── Session class ──────────────────────────────────────────────────────────────

class MockInterviewSession:
    def __init__(
        self,
        company: str = "",
        role: str = "",
        num_questions: int = 8,
        categories: Optional[list[str]] = None,
        timed: bool = False,
        time_limit_secs: int = 120,
    ):
        self.company = company
        self.role = role
        self.timed = timed
        self.time_limit_secs = time_limit_secs
        self.start_time = datetime.now()
        self.log: list[dict] = []

        # Build question pool
        pool: list[tuple[str, str]] = []
        target_cats = categories or list(DEFAULT_QUESTIONS.keys())
        for cat in target_cats:
            for q in DEFAULT_QUESTIONS.get(cat, []):
                pool.append((cat, q))
        random.shuffle(pool)
        self.questions = pool[:num_questions]

    # ── Core loop ──────────────────────────────────────────────────────────────

    def run(self) -> None:
        print_header(
            f"Mock Interview — {self.company or 'General'}"
            + (f" | {self.role}" if self.role else "")
        )
        print(
            f"  {len(self.questions)} questions  |  "
            + ("Timed" if self.timed else "Untimed")
            + "\n"
        )
        print("  Instructions:")
        print("  - Speak your answer aloud (or type a summary below).")
        print("  - After each answer, rate yourself on the rubric.")
        print("  - Press Enter to proceed to the next question.\n")
        input("  Ready? Press Enter to begin...\n")

        for i, (category, question) in enumerate(self.questions, 1):
            self._ask_question(i, category, question)

            # Energy check every 3 questions
            if i % 3 == 0 and i < len(self.questions):
                self._energy_check()

        self._end_session()

    def _ask_question(self, idx: int, category: str, question: str) -> None:
        print(f"\n  ── Question {idx}/{len(self.questions)} [{category}] ──")
        print(f"  {question}\n")

        if self.timed:
            print(f"  You have {self.time_limit_secs} seconds. Timer starts now...\n")
            start = time.time()

        answer_notes = input("  Your answer summary (optional notes): ").strip()

        elapsed = None
        if self.timed:
            elapsed = round(time.time() - start, 1)
            print(f"\n  Time taken: {elapsed}s (limit: {self.time_limit_secs}s)")
            if elapsed > self.time_limit_secs:
                print("  ⚠  Over time limit — work on being more concise.")

        # Self-scoring rubric
        scores = self._score_rubric()

        entry = {
            "question_num": idx,
            "category": category,
            "question": question,
            "answer_notes": answer_notes,
            "scores": scores,
            "elapsed_seconds": elapsed,
            "avg_score": round(sum(scores.values()) / len(scores), 2),
        }
        self.log.append(entry)

        avg = entry["avg_score"]
        print(f"\n  Self-score: {avg}/5", end="  ")
        if avg >= 4:
            print("Strong answer!")
        elif avg >= 3:
            print("Solid — review specificity.")
        else:
            print("Room to grow — revisit with STAR method.")

    def _score_rubric(self) -> dict[str, int]:
        print("\n  Rate yourself (1-5) on each criterion:")
        scores = {}
        for key, label in RUBRIC_CRITERIA:
            while True:
                raw = input(f"    {label} [1-5]: ").strip()
                if raw.isdigit() and 1 <= int(raw) <= 5:
                    scores[key] = int(raw)
                    break
                print("    Please enter a number between 1 and 5.")
        return scores

    def _energy_check(self) -> None:
        prompt = random.choice(ENERGY_PROMPTS)
        raw = input(f"\n  {prompt}").strip()
        energy = int(raw) if raw.isdigit() else 3
        encouragement = random.choice(ENCOURAGEMENT)
        if energy <= 2:
            print(f"  Low energy noted — take a breath. {encouragement}")
        else:
            print(f"  {encouragement}")

    def _end_session(self) -> None:
        duration = round((datetime.now() - self.start_time).total_seconds() / 60, 1)
        overall_avg = (
            round(sum(e["avg_score"] for e in self.log) / len(self.log), 2)
            if self.log else 0
        )

        print_header("Session Complete")
        print(f"  Duration     : {duration} minutes")
        print(f"  Questions    : {len(self.log)}")
        print(f"  Overall score: {overall_avg}/5\n")

        # Per-criterion summary
        if self.log:
            print("  Criterion breakdown:")
            for key, label in RUBRIC_CRITERIA:
                vals = [e["scores"].get(key, 0) for e in self.log]
                avg = round(sum(vals) / len(vals), 2)
                bar = "#" * int(avg)
                print(f"    {key:<14} {bar:<5} {avg}/5")

        # Weakest areas
        if self.log:
            criterion_avgs = {
                key: round(
                    sum(e["scores"].get(key, 0) for e in self.log) / len(self.log), 2
                )
                for key, _ in RUBRIC_CRITERIA
            }
            weakest = sorted(criterion_avgs.items(), key=lambda x: x[1])[:2]
            print(f"\n  Focus areas for next session: {', '.join(k for k, _ in weakest)}")

        self._save_session_log(duration, overall_avg)

    def _save_session_log(self, duration: float, overall_avg: float) -> None:
        ts = self.start_time.strftime("%Y%m%d_%H%M%S")
        filename = SESSION_LOG_DIR / f"mock_interview_{ts}.txt"

        with open(filename, "w") as f:
            f.write(f"Mock Interview Session — {ts}\n")
            f.write(f"Company: {self.company}  |  Role: {self.role}\n")
            f.write(f"Duration: {duration} min  |  Overall: {overall_avg}/5\n\n")
            for entry in self.log:
                f.write(f"Q{entry['question_num']} [{entry['category']}]: {entry['question']}\n")
                f.write(f"  Notes: {entry['answer_notes']}\n")
                f.write(f"  Scores: {entry['scores']}\n")
                f.write(f"  Avg: {entry['avg_score']}\n\n")

        print(f"\n  Session log saved: {filename}")


# ── Streamlit stub generator ───────────────────────────────────────────────────

STREAMLIT_STUB = '''\
"""
Streamlit Mock Interview App
Run: streamlit run mock_interview_app.py
"""
import random
import streamlit as st
from modules.interview_prep import DEFAULT_QUESTIONS

st.set_page_config(page_title="Mock Interview — Spencer", layout="centered")
st.title("Mock Interview Simulator")

category = st.selectbox("Question Category", ["All"] + list(DEFAULT_QUESTIONS.keys()))
num_q = st.slider("Number of questions", 3, 15, 8)

if st.button("Start Session"):
    pool = []
    if category == "All":
        for qs in DEFAULT_QUESTIONS.values():
            pool.extend(qs)
    else:
        pool = DEFAULT_QUESTIONS.get(category, [])
    random.shuffle(pool)
    st.session_state["questions"] = pool[:num_q]
    st.session_state["index"] = 0
    st.session_state["answers"] = []

if "questions" in st.session_state:
    idx = st.session_state.get("index", 0)
    questions = st.session_state["questions"]
    if idx < len(questions):
        q = questions[idx]
        st.subheader(f"Question {idx+1}/{len(questions)}")
        st.write(q)
        answer = st.text_area("Your answer (STAR format):", key=f"ans_{idx}")
        if st.button("Next Question"):
            st.session_state["answers"].append({"question": q, "answer": answer})
            st.session_state["index"] += 1
            st.experimental_rerun()
    else:
        st.success("Session complete! Review your answers below.")
        for i, entry in enumerate(st.session_state.get("answers", []), 1):
            st.markdown(f"**Q{i}:** {entry[\'question\']}")
            st.text(entry["answer"])
            st.divider()
'''


def generate_streamlit_app() -> Optional[str]:
    """Write the Streamlit stub to the project root and return its path."""
    out = Path(CONFIG["docs_output_dir"]).parent / "mock_interview_app.py"
    out.write_text(STREAMLIT_STUB)
    return str(out)


# ── Interactive flow ───────────────────────────────────────────────────────────

def interactive_mock_interview(config: dict) -> None:
    """CLI entry point for mock interview session."""
    print_header("Mock Interview Simulator")

    choice = input(
        "  [1] Run CLI mock interview\n"
        "  [2] Generate Streamlit web app\n"
        "  Choose: "
    ).strip()

    if choice == "2":
        path = generate_streamlit_app()
        print(f"\n  Streamlit app generated: {path}")
        print("  Run it with: streamlit run mock_interview_app.py")
        return

    company = input("  Target company (optional): ").strip()
    role = input("  Target role (optional): ").strip()

    print("  Categories: " + ", ".join(DEFAULT_QUESTIONS.keys()))
    cats_raw = input("  Choose categories (comma-separated, or Enter for all): ").strip()
    cats = [c.strip() for c in cats_raw.split(",") if c.strip()] or None

    num_q_raw = input("  Number of questions [default 8]: ").strip()
    num_q = int(num_q_raw) if num_q_raw.isdigit() else 8

    timed_raw = input("  Enable timed responses? [y/N]: ").strip().lower()
    timed = timed_raw in ("y", "yes")
    time_limit = 120
    if timed:
        tl = input("  Time limit per question in seconds [default 120]: ").strip()
        time_limit = int(tl) if tl.isdigit() else 120

    session = MockInterviewSession(
        company=company,
        role=role,
        num_questions=num_q,
        categories=cats,
        timed=timed,
        time_limit_secs=time_limit,
    )
    session.run()
