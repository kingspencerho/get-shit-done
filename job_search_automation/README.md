# Job Search Automation — Spencer (@KingSpencerHo)

A modular Python automation suite for unconventional job hunting and interview prep.

---

## Quick Start

```bash
# 1. Navigate to this directory
cd job_search_automation

# 2. Create and activate a virtual environment (recommended)
python3 -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure secrets via environment variables (NEVER commit these)
export SMTP_USER="you@gmail.com"
export SMTP_PASSWORD="your-app-password"   # Gmail App Password, not account password
export HUNTER_API_KEY="your-key"           # optional — hunter.io free tier works
export TWITTER_API_KEY="your-key"          # optional — Twitter Basic tier
export TWITTER_API_SECRET="..."
export TWITTER_ACCESS_TOKEN="..."
export TWITTER_ACCESS_SECRET="..."

# 5. Run the tool
python main.py
# or from the repo root:
python -m job_search_automation.main
```

---

## Feature Overview

### Job Search Strategies

| Feature | Module | Description |
|---|---|---|
| Company research | `company_research.py` | Scrapes company site, Reddit, Glassdoor; scores pain points |
| Proposal generator | `document_generator.py` | Outputs DOCX + PDF tailored value proposals |
| Email outreach | `outreach.py` | Hunter.io contact discovery + personalised SMTP emails |
| LinkedIn messages | `networking.py` | Ready-to-paste connection requests and InMails |
| Twitter networking | `networking.py` | Post scheduling, follow list, engagement search |
| CRM check-ins | `networking.py` + `database.py` | Quarterly reminders for every contact |

### Interview Preparation

| Feature | Module | Description |
|---|---|---|
| STAR builder | `interview_prep.py` | Guided STAR response construction for any question |
| Weakness pivots | `interview_prep.py` | Weakness → strength pivot library |
| Study guide export | `interview_prep.py` | Saves all responses to a reviewable text file |
| Mock interview | `mock_interview.py` | Timed CLI sessions with per-criterion self-scoring |
| Streamlit UI | `mock_interview.py` | Generates a web-based mock interview app |
| Pre-interview brief | `research_helper.py` | News, Crunchbase, interviewer checklists |
| Thank-you emails | `followup.py` | Personalised post-interview follow-ups |
| Scheduled follow-ups | `followup.py` | Queue and auto-dispatch delayed emails |

---

## Directory Structure

```
job_search_automation/
├── main.py                    # Entry point — main menu
├── requirements.txt
├── README.md
├── modules/
│   ├── config.py              # Settings + env-var loading
│   ├── utils.py               # Shared HTTP, parsing, CLI helpers
│   ├── database.py            # SQLite CRM (companies, contacts, apps)
│   ├── company_research.py    # Web scraping + pain-point detection
│   ├── document_generator.py  # DOCX / PDF proposal builder
│   ├── outreach.py            # Hunter.io + SMTP email automation
│   ├── networking.py          # Twitter API + LinkedIn templates
│   ├── interview_prep.py      # STAR builder + question bank
│   ├── mock_interview.py      # Mock interview simulator
│   ├── research_helper.py     # Pre-interview research briefings
│   └── followup.py            # Thank-you + scheduled follow-ups
├── data/                      # SQLite DB + opt-out list (auto-created)
├── logs/                      # Activity logs (auto-created)
└── generated_docs/            # Proposals, briefings, study guides (auto-created)
```

---

## Configuration

Non-sensitive settings are saved to `config.json` after first run. Sensitive
credentials (passwords, API keys) must be passed via environment variables —
they are never written to disk.

| Environment Variable | Purpose |
|---|---|
| `SMTP_USER` | Your Gmail or SMTP address |
| `SMTP_PASSWORD` | Gmail App Password (enable 2FA first) |
| `HUNTER_API_KEY` | Hunter.io for contact discovery (free tier: 25 searches/mo) |
| `TWITTER_API_KEY` | Twitter Developer App key |
| `TWITTER_API_SECRET` | Twitter Developer App secret |
| `TWITTER_ACCESS_TOKEN` | Twitter OAuth access token |
| `TWITTER_ACCESS_SECRET` | Twitter OAuth access secret |
| `OPENAI_API_KEY` | Optional — for AI-assisted response drafting |

---

## Ethical Guidelines

This tool is designed for **ethical, compliant use**:

- All web scraping respects `robots.txt` by default
- Polite crawl delays prevent server overload
- Email anti-spam controls: 24h minimum between emails to same address
- Opt-out list honoured automatically
- No LinkedIn scraping (ToS violation) — templates generated for manual use
- No purchased contact lists
- Every email action is logged for auditability
- Rate limits observed for all external APIs

---

## Gmail App Password Setup

1. Enable 2-Factor Authentication on your Google account
2. Go to **Google Account → Security → App Passwords**
3. Generate a password for "Mail" → use it as `SMTP_PASSWORD`

---

## Optional: Streamlit Mock Interview Web UI

```bash
pip install streamlit
python main.py   # choose "Run mock interview simulator" → "Generate Streamlit app"
streamlit run mock_interview_app.py
```
