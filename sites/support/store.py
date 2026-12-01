"""Support accounts, local tickets and durable chat history."""

import time
from uuid import uuid4

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, String, Text, and_, or_, select, update
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from shared.database import engine


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "support_accounts"
    __table_args__ = (CheckConstraint("role IN ('rev', 'dev')"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    devrev_user_id: Mapped[str] = mapped_column(String(255), unique=True)
    role: Mapped[str] = mapped_column(String(3))
    team: Mapped[str | None] = mapped_column(String(80))


class Ticket(Base):
    __tablename__ = "support_demo_tickets"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40))
    requester: Mapped[str] = mapped_column(String(255))
    assignee: Mapped[str] = mapped_column(String(255))
    team: Mapped[str] = mapped_column(String(80))
    customer_visible: Mapped[bool]


class Reply(Base):
    __tablename__ = "support_demo_replies"
    __table_args__ = (CheckConstraint("visibility IN ('external', 'internal')"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey(Ticket.id), index=True)
    author: Mapped[str] = mapped_column(String(80))
    body: Mapped[str] = mapped_column(Text)
    visibility: Mapped[str] = mapped_column(String(8))


class Turn(Base):
    __tablename__ = "support_chat_turns"
    __table_args__ = (
        CheckConstraint("state IN ('pending', 'answered', 'failed')"),
        CheckConstraint("mode IN ('demo', 'agent-preview')"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    account_id: Mapped[str] = mapped_column(ForeignKey(Account.id), index=True)
    mode: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[int] = mapped_column(BigInteger)
    message: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(8), default="pending")
    answer: Mapped[str | None] = mapped_column(Text)


Index(
    "uq_support_pending_turn", Turn.account_id, Turn.mode, unique=True,
    sqlite_where=Turn.state == "pending", postgresql_where=Turn.state == "pending",
)


def init_schema(*, demo: bool) -> None:
    tables = [Account.__table__, Turn.__table__]
    if demo:
        tables.extend([Ticket.__table__, Reply.__table__])
    Base.metadata.create_all(engine, tables=tables)


def allowed_tickets(account: Account):
    if account.role == "rev":
        return select(Ticket).where(
            Ticket.requester == account.devrev_user_id, Ticket.customer_visible.is_(True)
        )
    assigned = Ticket.assignee == account.devrev_user_id
    if account.team:
        assigned = or_(assigned, Ticket.team == account.team)
    return select(Ticket).where(assigned)


def visible_replies(db: Session, ticket: Ticket, account: Account):
    query = select(Reply).where(Reply.ticket_id == ticket.id).order_by(Reply.id)
    if account.role == "rev":
        query = query.where(Reply.visibility == "external")
    return db.scalars(query).all()


def now_ms() -> int:
    return int(time.time() * 1000)


def complete_turn(db: Session, turn_id: str, account_id: str, mode: str, state: str, answer: str):
    db.execute(
        update(Turn)
        .where(
            Turn.id == turn_id, Turn.account_id == account_id, Turn.mode == mode,
            Turn.state == "pending",
            Turn.created_at > now_ms() - 180_000,
        )
        .values(state=state, answer=answer)
    )
    db.commit()


def refresh_pending(db: Session, account_id: str, mode: str) -> None:
    now = now_ms()
    pending = and_(Turn.account_id == account_id, Turn.mode == mode, Turn.state == "pending")
    if mode == "demo":
        db.execute(
            update(Turn).where(pending, Turn.created_at <= now - 2_000, Turn.message == "失敗テスト")
            .values(state="failed", answer="処理に失敗しました。時間をおいてもう一度お試しください。")
        )
        db.execute(
            update(Turn).where(pending, Turn.created_at <= now - 2_000)
            .values(state="answered", answer="メッセージを受け付けました。既存のお問い合わせは「チケット」から確認できます。")
        )
    else:
        db.execute(
            update(Turn).where(pending, Turn.created_at <= now - 180_000)
            .values(state="failed", answer="返答の待機時間を過ぎました。時間をおいてもう一度お試しください。")
        )
    db.commit()
