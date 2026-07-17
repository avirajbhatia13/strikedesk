"""Central config. The ONLY place that reads environment variables.

Secrets live in the repo-root .env (gitignored). Nothing here or downstream
may ever log or print a secret value.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# .env sits at the repo root, two levels above this file (backend/app/config.py).
REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    kite_api_key: str
    kite_api_secret: str
    kite_access_token: str
    database_url: str


def get_settings() -> Settings:
    settings = Settings(
        kite_api_key=os.getenv("KITE_API_KEY", ""),
        kite_api_secret=os.getenv("KITE_API_SECRET", ""),
        kite_access_token=os.getenv("KITE_ACCESS_TOKEN", ""),
        database_url=os.getenv("DATABASE_URL", ""),
    )
    missing = [name for name, value in vars(settings).items() if not value]
    if missing:
        raise RuntimeError(
            f"Missing required settings: {', '.join(missing)}. "
            f"Copy .env.example to .env and fill them in."
        )
    return settings
