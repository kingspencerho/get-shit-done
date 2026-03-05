"""
Configuration management for the Job Search Automation Tool.
Loads settings from environment variables and a local config file.
"""

import os
import json
import logging
from pathlib import Path
from typing import Optional

# ── Default paths ──────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"
DOCS_DIR = BASE_DIR / "generated_docs"
CONFIG_FILE = BASE_DIR / "config.json"

# ── Ensure runtime dirs exist ──────────────────────────────────────────────────
for _d in (DATA_DIR, LOGS_DIR, DOCS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# ── Logging setup ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOGS_DIR / "job_search.log"),
    ],
)
logger = logging.getLogger("job_search")


def load_config() -> dict:
    """
    Load configuration from config.json (if it exists) and overlay any
    environment-variable overrides.  Returns a fully-merged config dict.
    """
    defaults = {
        # ── User identity ──────────────────────────────────────────────────
        "user_name": "Spencer",
        "user_handle": "@KingSpencerHo",
        "user_skills": [],           # populated interactively on first run
        "user_industry": "",         # populated interactively on first run

        # ── Email / SMTP ───────────────────────────────────────────────────
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 587,
        "smtp_user": "",             # set via env: SMTP_USER
        "smtp_password": "",         # set via env: SMTP_PASSWORD
        "sender_name": "Spencer",

        # ── API keys (all sourced from env vars for security) ─────────────
        "hunter_api_key": "",        # set via env: HUNTER_API_KEY
        "twitter_api_key": "",       # set via env: TWITTER_API_KEY
        "twitter_api_secret": "",    # set via env: TWITTER_API_SECRET
        "twitter_access_token": "",  # set via env: TWITTER_ACCESS_TOKEN
        "twitter_access_secret": "", # set via env: TWITTER_ACCESS_SECRET
        "openai_api_key": "",        # set via env: OPENAI_API_KEY (optional AI assist)

        # ── Scraping behaviour ─────────────────────────────────────────────
        "request_delay_seconds": 2,  # polite crawl delay
        "max_pages_per_site": 5,
        "respect_robots_txt": True,

        # ── CRM / scheduler ───────────────────────────────────────────────
        "crm_db_path": str(DATA_DIR / "crm.db"),
        "checkin_interval_days": 90,

        # ── Document generation ────────────────────────────────────────────
        "docs_output_dir": str(DOCS_DIR),

        # ── Mock interview ─────────────────────────────────────────────────
        "interview_question_bank": str(DATA_DIR / "interview_questions.json"),
    }

    # Load from file if present
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r") as fh:
                file_cfg = json.load(fh)
            defaults.update(file_cfg)
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Could not load config.json: %s", exc)

    # Environment-variable overrides (never store secrets in files)
    env_map = {
        "SMTP_USER": "smtp_user",
        "SMTP_PASSWORD": "smtp_password",
        "HUNTER_API_KEY": "hunter_api_key",
        "TWITTER_API_KEY": "twitter_api_key",
        "TWITTER_API_SECRET": "twitter_api_secret",
        "TWITTER_ACCESS_TOKEN": "twitter_access_token",
        "TWITTER_ACCESS_SECRET": "twitter_access_secret",
        "OPENAI_API_KEY": "openai_api_key",
    }
    for env_key, cfg_key in env_map.items():
        val = os.getenv(env_key)
        if val:
            defaults[cfg_key] = val

    return defaults


def save_config(cfg: dict) -> None:
    """Persist non-sensitive config keys to config.json."""
    sensitive = {"smtp_password", "hunter_api_key", "twitter_api_secret",
                 "twitter_access_secret", "openai_api_key"}
    safe = {k: v for k, v in cfg.items() if k not in sensitive}
    try:
        with open(CONFIG_FILE, "w") as fh:
            json.dump(safe, fh, indent=2)
    except OSError as exc:
        logger.error("Failed to save config: %s", exc)


# ── Module-level singleton ─────────────────────────────────────────────────────
CONFIG: dict = load_config()
