"""
Generate a cryptographically secure one-time ADMIN_SETUP_TOKEN for JNANASIRI.

Usage:
    python scripts/generate_setup_token.py

Security notes:
- Store the generated token ONLY in backend/.env (local) or your hosting provider's
  encrypted environment variables (Render / Railway / etc.).
- NEVER paste it into frontend code, Git commits, screenshots, or public chats.
- Delete ADMIN_SETUP_TOKEN from your environment after creating the initial Admin account.
"""
from __future__ import annotations

import secrets


def main() -> None:
    token = secrets.token_urlsafe(32)
    print(f"ADMIN_SETUP_TOKEN={token}")


if __name__ == "__main__":
    main()
