"""Initialize support tables or provision users on the configured database."""

import argparse
from getpass import getpass

from sqlalchemy import select
from werkzeug.security import generate_password_hash

from shared.database import SessionLocal

from .config import settings
from .store import Account, Reply, Ticket, init_schema

DEMO_USERS = (
    ("customer-a", "rev", "demo-rev-a", None),
    ("customer-b", "rev", "demo-rev-b", None),
    ("staff-a", "dev", "demo-dev-a", "窓口"),
    ("staff-b", "dev", "demo-dev-b", "運用"),
    ("long.email.address.for.production.header.verification+customer@example.com", "rev", "demo-rev-long", None),
    ("long.email.address.for.production.header.verification+partner@example.com", "rev", "demo-rev-partner", None),
    ("long.email.address.for.production.header.verification+operator@example.com", "rev", "demo-rev-op", None),
)


def seed_demo() -> None:
    init_schema(demo=True)
    with SessionLocal.begin() as db:
        for username, role, devrev_id, team in DEMO_USERS:
            if not db.scalar(select(Account).where(Account.username == username)):
                db.add(Account(username=username, role=role, devrev_user_id=devrev_id, team=team,
                               password_hash=generate_password_hash("support-demo-2026", method="pbkdf2:sha256")))
        for id_, title, requester, assignee, team, visible in (
            ("DEMO-101", "予約内容を変更したい", "demo-rev-a", "demo-dev-a", "窓口", True),
            ("DEMO-102", "領収書の発行について", "demo-rev-b", "demo-dev-b", "運用", True),
            ("DEMO-103", "対応状況の社内確認", "demo-rev-a", "demo-dev-b", "窓口", False),
            ("DEMO-104", "予約メールを再送してほしい", "demo-rev-b", "demo-dev-a", "運用", True),
        ):
            if db.get(Ticket, id_):
                continue
            db.add(Ticket(id=id_, title=title, description="デモ用のお問い合わせです。",
                          status="対応中", requester=requester, assignee=assignee, team=team,
                          customer_visible=visible))
            db.flush()
            db.add_all([
                Reply(ticket_id=id_, author="サポート担当", body="お問い合わせを受け付けました。", visibility="external"),
                Reply(ticket_id=id_, author="社内担当", body="社内メモ：対応内容をチーム内で確認中です。", visibility="internal"),
            ])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo")
    provision = commands.add_parser("add-account")
    provision.add_argument("username")
    provision.add_argument("role", choices=("rev", "dev"))
    provision.add_argument("devrev_user_id")
    provision.add_argument("--team", help="DevRev group DON for a Dev user")
    args = parser.parse_args()
    cfg = settings()
    if not cfg.enabled:
        parser.error("Enable support on a permitted demo or preview database")
    if args.command == "demo":
        if cfg.mode != "demo":
            parser.error("Demo setup requires SUPPORT_MODE=demo and a local SQLite database")
        seed_demo()
        return
    if cfg.mode != "agent-preview":
        parser.error("Account provisioning requires SUPPORT_MODE=agent-preview")
    username = args.username.strip()
    required_kind = ":revu/" if args.role == "rev" else ":devu/"
    if not username or len(username) > 80 or not args.devrev_user_id.startswith("don:") \
            or required_kind not in args.devrev_user_id or len(args.devrev_user_id) > 255:
        parser.error("Use a valid username and a matching DevRev user DON")
    if args.team and (args.role != "dev" or not args.team.startswith("don:") or ":group/" not in args.team
                      or len(args.team) > 80):
        parser.error("Team must be a DevRev group DON for a Dev user")
    password = getpass("Password: ")
    if not 12 <= len(password) <= 128 or password != getpass("Confirm password: "):
        parser.error("Passwords must match and contain 12–128 characters")
    init_schema(demo=False)
    with SessionLocal.begin() as db:
        db.add(Account(username=username, role=args.role, devrev_user_id=args.devrev_user_id, team=args.team,
                       password_hash=generate_password_hash(password, method="pbkdf2:sha256")))


if __name__ == "__main__":
    main()
