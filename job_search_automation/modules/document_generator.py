"""
Document Generator Module
--------------------------
Produces tailored Word (.docx) and PDF proposal / strategy decks for a
target company based on identified pain points and the user's skills.

Libraries used:
  python-docx  — DOCX generation
  reportlab    — PDF generation (fallback / alternative)
"""

import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from .config import CONFIG
from .utils import slugify, print_header

logger = logging.getLogger("job_search.docs")

OUTPUT_DIR = Path(CONFIG["docs_output_dir"])
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ── DOCX helpers ───────────────────────────────────────────────────────────────

def _try_import_docx():
    try:
        from docx import Document
        from docx.shared import Pt, RGBColor, Inches
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        return Document, Pt, RGBColor, Inches, WD_ALIGN_PARAGRAPH
    except ImportError:
        return None


def _try_import_reportlab():
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from reportlab.lib.units import inch
        return SimpleDocTemplate, Paragraph, Spacer, getSampleStyleSheet, letter, inch
    except ImportError:
        return None


# ── Core proposal content builder ─────────────────────────────────────────────

def _build_proposal_content(
    company_name: str,
    pain_points: list[tuple[str, int]],
    user_name: str,
    user_skills: list[str],
    custom_solution: str = "",
) -> dict:
    """Return a structured dict of sections for the proposal."""
    date_str = datetime.now().strftime("%B %d, %Y")
    top_pain = pain_points[0][0].replace("_", " ") if pain_points else "operational efficiency"

    skill_str = (
        ", ".join(user_skills) if user_skills
        else "cross-functional collaboration, problem-solving, and strategic thinking"
    )

    sections = {
        "title": f"Value Proposal for {company_name}",
        "subtitle": f"Prepared by {user_name}  |  {date_str}",
        "executive_summary": (
            f"This proposal outlines how {user_name}'s expertise in {skill_str} "
            f"can directly address {company_name}'s most pressing challenges, "
            f"particularly in the area of {top_pain}."
        ),
        "identified_challenges": [
            f"{cat.replace('_', ' ').title()} (signal strength: {score})"
            for cat, score in (pain_points[:5] if pain_points else [("General Growth", 1)])
        ],
        "proposed_solutions": _generate_solutions(pain_points, user_skills, company_name),
        "custom_solution": custom_solution,
        "about_spencer": (
            f"{user_name} is a results-driven professional with skills in {skill_str}. "
            f"Known for bridging strategic vision with hands-on execution, "
            f"{user_name} brings a track record of delivering measurable impact."
        ),
        "call_to_action": (
            f"I'd love to schedule a 20-minute call to explore how I can contribute "
            f"to {company_name}'s goals. Please reach out at your convenience."
        ),
    }
    return sections


def _generate_solutions(
    pain_points: list[tuple[str, int]],
    user_skills: list[str],
    company_name: str,
) -> list[str]:
    templates = {
        "tech_debt": (
            "Conduct a rapid technical audit and deliver a prioritised roadmap "
            "for resolving high-risk legacy components — reducing incident frequency "
            "and accelerating feature velocity."
        ),
        "scaling": (
            "Design and implement lightweight operational frameworks that let "
            f"{company_name} scale headcount and output without proportional "
            "increases in overhead or coordination costs."
        ),
        "ux_problems": (
            "Lead a structured UX discovery sprint — combining user interviews, "
            "heatmap analysis, and rapid prototyping — to surface the highest-impact "
            "improvements in the shortest time."
        ),
        "culture": (
            "Introduce evidence-based people-operations practices (async comms norms, "
            "structured 1:1 cadences, transparent OKRs) to improve retention and "
            "reduce burnout without large budget commitments."
        ),
        "market": (
            "Develop a competitive positioning refresh grounded in customer-voice "
            "research, identifying differentiated angles that re-energise "
            f"{company_name}'s market presence."
        ),
        "operations": (
            "Map current workflows, identify automation opportunities, and deploy "
            "no-/low-code solutions (or lightweight scripts) that reclaim 10–20% "
            "of team capacity within 60 days."
        ),
    }
    solutions = []
    for cat, _ in pain_points[:3]:
        sol = templates.get(cat, f"Apply targeted expertise to address {cat.replace('_',' ')} challenges.")
        solutions.append(sol)
    if not solutions:
        solutions.append(
            "Bring fresh perspective and structured problem-solving to drive "
            "measurable improvements across key business functions."
        )
    return solutions


# ── DOCX output ───────────────────────────────────────────────────────────────

def generate_docx(
    company_name: str,
    pain_points: list[tuple[str, int]],
    user_name: str,
    user_skills: list[str],
    custom_solution: str = "",
) -> Optional[str]:
    """Generate a DOCX proposal. Returns output file path or None."""
    imports = _try_import_docx()
    if imports is None:
        logger.warning("python-docx not installed; skipping DOCX output.")
        return None

    Document, Pt, RGBColor, Inches, WD_ALIGN_PARAGRAPH = imports
    content = _build_proposal_content(
        company_name, pain_points, user_name, user_skills, custom_solution
    )

    doc = Document()

    # Style the document
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    # Title
    title_para = doc.add_heading(content["title"], level=0)
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub = doc.add_paragraph(content["subtitle"])
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub.runs[0].font.size = Pt(10)
    sub.runs[0].font.color.rgb = RGBColor(0x55, 0x55, 0x55)
    doc.add_paragraph()

    # Sections
    def add_section(heading: str, body):
        doc.add_heading(heading, level=1)
        if isinstance(body, list):
            for item in body:
                p = doc.add_paragraph(style="List Bullet")
                p.add_run(item)
        else:
            doc.add_paragraph(body)
        doc.add_paragraph()

    add_section("Executive Summary", content["executive_summary"])
    add_section("Identified Challenges", content["identified_challenges"])
    add_section("Proposed Solutions", content["proposed_solutions"])

    if content["custom_solution"]:
        add_section("Custom Proposal", content["custom_solution"])

    add_section("About " + user_name, content["about_spencer"])
    add_section("Next Steps", content["call_to_action"])

    filename = f"{slugify(company_name)}_proposal_{datetime.now().strftime('%Y%m%d')}.docx"
    out_path = OUTPUT_DIR / filename
    doc.save(str(out_path))
    logger.info("DOCX saved: %s", out_path)
    return str(out_path)


# ── PDF output ────────────────────────────────────────────────────────────────

def generate_pdf(
    company_name: str,
    pain_points: list[tuple[str, int]],
    user_name: str,
    user_skills: list[str],
    custom_solution: str = "",
) -> Optional[str]:
    """Generate a PDF proposal. Returns output file path or None."""
    imports = _try_import_reportlab()
    if imports is None:
        logger.warning("reportlab not installed; skipping PDF output.")
        return None

    SimpleDocTemplate, Paragraph, Spacer, getSampleStyleSheet, letter, inch = imports
    content = _build_proposal_content(
        company_name, pain_points, user_name, user_skills, custom_solution
    )

    filename = f"{slugify(company_name)}_proposal_{datetime.now().strftime('%Y%m%d')}.pdf"
    out_path = OUTPUT_DIR / filename

    doc = SimpleDocTemplate(str(out_path), pagesize=letter,
                            rightMargin=inch, leftMargin=inch,
                            topMargin=inch, bottomMargin=inch)
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph(content["title"], styles["Title"]))
    story.append(Paragraph(content["subtitle"], styles["Normal"]))
    story.append(Spacer(1, 0.3 * inch))

    def add_pdf_section(heading: str, body):
        story.append(Paragraph(heading, styles["Heading1"]))
        if isinstance(body, list):
            for item in body:
                story.append(Paragraph(f"• {item}", styles["Normal"]))
        else:
            story.append(Paragraph(body, styles["Normal"]))
        story.append(Spacer(1, 0.2 * inch))

    add_pdf_section("Executive Summary", content["executive_summary"])
    add_pdf_section("Identified Challenges", content["identified_challenges"])
    add_pdf_section("Proposed Solutions", content["proposed_solutions"])
    if content["custom_solution"]:
        add_pdf_section("Custom Proposal", content["custom_solution"])
    add_pdf_section("About " + user_name, content["about_spencer"])
    add_pdf_section("Next Steps", content["call_to_action"])

    doc.build(story)
    logger.info("PDF saved: %s", out_path)
    return str(out_path)


# ── Interactive flow ──────────────────────────────────────────────────────────

def interactive_generate_doc(config: dict, research_result: Optional[dict] = None) -> None:
    """CLI flow for generating a proposal document."""
    print_header("Generate Value Proposal Document")

    if research_result:
        company_name = research_result["name"]
        pain_points = research_result.get("pain_points", [])
        print(f"  Using research data for: {company_name}")
    else:
        company_name = input("  Company name: ").strip()
        pain_input = input("  Pain points (comma-separated, e.g. tech_debt,scaling): ").strip()
        pain_points = [(p.strip(), 1) for p in pain_input.split(",") if p.strip()]

    user_name = config.get("user_name", "Spencer")
    user_skills = config.get("user_skills", [])
    if not user_skills:
        raw = input("  Your key skills (comma-separated): ").strip()
        user_skills = [s.strip() for s in raw.split(",") if s.strip()]

    custom = input("  Optional: add a custom solution paragraph (or Enter to skip): ").strip()

    fmt = input("  Output format — [1] DOCX  [2] PDF  [3] Both (default: 3): ").strip()

    paths = []
    if fmt in ("", "3", "both"):
        p1 = generate_docx(company_name, pain_points, user_name, user_skills, custom)
        p2 = generate_pdf(company_name, pain_points, user_name, user_skills, custom)
        paths = [p for p in (p1, p2) if p]
    elif fmt == "1":
        p = generate_docx(company_name, pain_points, user_name, user_skills, custom)
        if p:
            paths = [p]
    elif fmt == "2":
        p = generate_pdf(company_name, pain_points, user_name, user_skills, custom)
        if p:
            paths = [p]

    if paths:
        print("\n  Documents generated:")
        for path in paths:
            print(f"    {path}")
    else:
        print("\n  No documents generated (are python-docx and/or reportlab installed?)")
