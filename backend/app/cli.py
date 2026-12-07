"""Local administrative CLI for host-side ProfitLens maintenance (TC-AUTH-08)."""

import argparse
import getpass
import sys
from typing import Sequence

from app.core.concurrency import ConcurrencyGuards
from app.core.config import load_settings
from app.core.exceptions import AppError
from app.core.rate_limiter import PostgresRateLimiter
from app.db.database import dispose_db_engine, get_db_engine
from app.services.auth_service import AuthService
from app.services.email_service import create_email_service
from sqlalchemy.orm import Session


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)

    reset_parser = subparsers.add_parser(
        "reset-password",
        help="Reset a local user password interactively via hidden prompt.",
    )
    reset_parser.add_argument("--email", required=True, help="Account email address")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Execute ProfitLens local CLI command cleanly without accepting plaintext password flags."""
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "reset-password":
        new_password = getpass.getpass("New passphrase (hidden): ")
        confirm_password = getpass.getpass("Confirm passphrase (hidden): ")
        if new_password != confirm_password:
            print("Passphrases did not match.", file=sys.stderr)
            return 1

        cfg = load_settings()
        auth = AuthService(
            cfg=cfg,
            concurrency=ConcurrencyGuards(cfg),
            rate_limiter=PostgresRateLimiter(),
            email_service=create_email_service(cfg),
        )
        engine = get_db_engine(cfg.database_url)
        try:
            with Session(engine) as db:
                user_id = auth.admin_reset_password_cli(
                    db, email=args.email, new_password=new_password
                )
            print(f"Password updated and all sessions revoked for user {user_id}.")
            return 0
        except AppError as exc:
            print(f"Error [{exc.code}]: {exc.message}", file=sys.stderr)
            return 1
        finally:
            dispose_db_engine()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
