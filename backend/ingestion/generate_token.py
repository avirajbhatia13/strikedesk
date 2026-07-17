"""Daily Kite login flow. Access tokens expire every day at ~6am IST.

Usage: make token
Prints the Kite login URL; after logging in, the browser redirects to a URL
containing `request_token=...` — paste that value here. The resulting access
token is written straight into .env and never printed anywhere.
"""

import os
import re

from kiteconnect import KiteConnect

# Importing app.config runs load_dotenv(); we read the two keys directly with
# os.getenv because get_settings() requires KITE_ACCESS_TOKEN, which is the
# very thing this script exists to produce.
from app.config import REPO_ROOT


def main() -> None:
    api_key = os.getenv("KITE_API_KEY", "")
    api_secret = os.getenv("KITE_API_SECRET", "")
    if not api_key or not api_secret:
        raise SystemExit("Fill KITE_API_KEY and KITE_API_SECRET in .env first.")

    kite = KiteConnect(api_key=api_key)
    print(f"1. Open and log in: {kite.login_url()}")
    request_token = input("2. Paste the request_token from the redirect URL: ").strip()

    session = kite.generate_session(request_token, api_secret=api_secret)
    access_token = session["access_token"]

    env_path = REPO_ROOT / ".env"
    text = env_path.read_text()
    line = f"KITE_ACCESS_TOKEN={access_token}"
    if re.search(r"^KITE_ACCESS_TOKEN=.*$", text, flags=re.MULTILINE):
        text = re.sub(r"^KITE_ACCESS_TOKEN=.*$", line, text, flags=re.MULTILINE)
    else:
        text = text.rstrip("\n") + "\n" + line + "\n"
    env_path.write_text(text)
    print("3. Access token saved to .env — valid until ~6am IST tomorrow.")


if __name__ == "__main__":
    main()
