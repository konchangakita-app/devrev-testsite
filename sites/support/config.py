import os
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from pydantic_settings import BaseSettings, SettingsConfigDict

from shared.settings import REPO_ROOT, is_sqlite_database


class PreviewAccount(BaseModel):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    username: str = Field(min_length=1, max_length=80)
    password_hash: str = Field(pattern=r"^pbkdf2:sha256:")
    role: Literal["rev", "dev"]
    devrev_user_id: str
    conversation_id: str = Field(pattern=r"^don:core:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:conversation/[A-Za-z0-9]+$")
    team: str | None = None

    @model_validator(mode="after")
    def validate_identity(self):
        tenant = self.conversation_id.split(":")[2:4]
        identity = self.devrev_user_id.split(":")
        expected = "revu/" if self.role == "rev" else "devu/"
        if len(identity) != 5 or identity[:2] != ["don", "identity"] \
                or identity[2:4] != tenant or not identity[4].startswith(expected):
            raise ValueError("Preview account and Conversation must belong to the same DevRev tenant")
        return self


class SupportSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_prefix="SUPPORT_", extra="ignore"
    )

    mode: Literal["disabled", "demo", "agent-preview", "conversation-preview"] = "disabled"
    preview_accounts: list[PreviewAccount] = Field(default_factory=list)
    preview_session_key: str = ""
    conversation_token: str = ""
    ticket_token: str = ""
    ticket_fixtures: str = ""
    ticket_reply_fixture: str = ""
    ticket_reply_token: str = ""
    agent_token: str = ""
    agent_id: str = ""
    webhook_id: str = ""
    webhook_secret: str = ""
    webhook_verify_key: str = ""
    agent_route: Literal["beta", "internal"] = "beta"

    @model_validator(mode="after")
    def validate_accounts(self):
        for name in ("id", "username", "devrev_user_id", "conversation_id"):
            if len({getattr(account, name) for account in self.preview_accounts}) != len(self.preview_accounts):
                raise ValueError(f"Preview account {name} must be unique")
        return self

    @property
    def tickets_enabled(self) -> bool:
        return self.mode == "demo" or bool(self.ticket_token and self.ticket_fixtures)

    @property
    def ticket_replies_enabled(self) -> bool:
        return (
            self.mode == "conversation-preview" and self.enabled and self.tickets_enabled
            and bool(self.ticket_reply_fixture and self.ticket_reply_token)
        )

    @property
    def enabled(self) -> bool:
        if self.mode == "demo":
            return not os.environ.get("VERCEL") and is_sqlite_database()
        if self.mode == "agent-preview":
            return os.environ.get("VERCEL_ENV") != "production" and not is_sqlite_database()
        if self.mode == "conversation-preview":
            return (
                os.environ.get("VERCEL_ENV") == "preview"
                and len(self.preview_session_key) >= 32
                and bool(self.preview_accounts and self.conversation_token)
            )
        return False


@lru_cache
def settings() -> SupportSettings:
    return SupportSettings()
