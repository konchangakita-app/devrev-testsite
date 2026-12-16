import os
import re
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field, SecretStr, model_validator

from pydantic_settings import BaseSettings, SettingsConfigDict

from shared.settings import REPO_ROOT, is_sqlite_database

KON_JP_TENANT = ["dvrv-jp-1", "devo/6M2YuzjOnn"]


class PreviewAccount(BaseModel):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    username: str = Field(min_length=1, max_length=80)
    password_hash: str | None = Field(default=None, pattern=r"^pbkdf2:sha256:")
    role: Literal["rev", "dev"]
    devrev_user_id: str
    conversation_id: str | None = Field(default=None, pattern=r"^don:core:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:conversation/[A-Za-z0-9]+$")
    conversation_ids: list[str] = Field(default_factory=list)
    team: str | None = None
    rev_user_ref: str | None = Field(default=None, min_length=1, max_length=512)

    @model_validator(mode="after")
    def validate_identity(self):
        kind = "revu" if self.role == "rev" else "devu"
        pattern = rf"don:identity:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:{kind}/[A-Za-z0-9_-]+"
        if not re.fullmatch(pattern, self.devrev_user_id):
            raise ValueError("Configured account must have a matching DevRev user ID")
        if self.conversation_id and self.conversation_id.split(":")[2:4] != self.devrev_user_id.split(":")[2:4]:
            raise ValueError("Configured account and Conversation must belong to the same DevRev tenant")
        for conversation in self.conversation_ids:
            if not re.fullmatch(r"don:core:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:conversation/[A-Za-z0-9]+", conversation):
                raise ValueError("Invalid Conversation ID")
            if conversation.split(":")[2:4] != self.devrev_user_id.split(":")[2:4]:
                raise ValueError("Conversation must belong to the account tenant")
        return self


class SupportSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_prefix="SUPPORT_", extra="ignore"
    )

    mode: Literal["disabled", "demo", "agent-preview", "conversation-preview", "conversation-production", "ticket-local"] = "disabled"
    preview_accounts: list[PreviewAccount] = Field(default_factory=list)
    production_accounts: list[PreviewAccount] = Field(default_factory=list)
    production_page_accounts: list[PreviewAccount] = Field(default_factory=list)
    page_shells_enabled: bool = False
    page_shell_access: dict[str, list[Literal["customer", "operator"]]] = Field(default_factory=dict)
    page_groups: dict[Literal["customer", "operator"], list[str]] = Field(default_factory=dict)
    page_workspaces_enabled: bool = False
    articles_enabled: bool = False
    article_catalog: dict[str, Literal["A", "B", "internal"]] = Field(default_factory=dict, max_length=50)
    article_groups: dict[Literal["A", "B", "internal"], list[str]] = Field(default_factory=dict)
    article_resource_hosts: list[str] = Field(default_factory=list)
    article_body_download_hosts: list[str] = Field(default_factory=list)
    customer_ticket_reads_enabled: bool = False
    customer_plug_enabled: bool = False
    customer_plug_app_id: str = ""
    customer_creates_enabled: bool = False
    customer_replies_enabled: bool = False
    customer_reply_tickets: list[str] = Field(default_factory=list)
    customer_write_workspaces: list[str] = Field(default_factory=list)
    customer_create_token: SecretStr = SecretStr("")
    created_ticket_routing_enabled: bool = False
    created_ticket_signing_key: SecretStr = SecretStr("")
    created_ticket_operator_groups: dict[str, list[str]] = Field(default_factory=dict)
    created_ticket_operator_role: str = ""
    customer_create_part: str = Field(
        default="", pattern=r"^$|^don:core:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:(?:product|capability|feature|enhancement|runnable|linkable|part)/[A-Za-z0-9]+$",
    )
    customer_create_owner: str = Field(
        default="", pattern=r"^$|^don:identity:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:devu/[A-Za-z0-9_-]+$",
    )
    operator_ticket_reads_enabled: bool = False
    operator_replies_enabled: bool = False
    operator_reply_tickets: list[str] = Field(default_factory=list)
    operator_workspace_access: dict[str, list[str]] = Field(default_factory=dict)
    staff_enabled: bool = False
    staff_ticket_reads_enabled: bool = False
    staff_replies_enabled: bool = False
    staff_identity_token: SecretStr = SecretStr("")
    staff_auth_mode: Literal["delegated", "self-token"] = "delegated"
    staff_self_tokens: dict[str, SecretStr] = Field(default_factory=dict, max_length=50)
    staff_workspace_access: dict[str, list[str]] = Field(default_factory=dict)
    preview_session_key: str = ""
    conversation_token: str = ""
    portal_directory_token: SecretStr = SecretStr("")
    production_rev_aat: SecretStr = SecretStr("")
    ticket_token: str = ""
    ticket_fixtures: str = ""
    preview_ticket_create_part: str = Field(
        default="", pattern=r"^$|^don:core:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:(?:product|capability|feature|enhancement|runnable|linkable|part)/[A-Za-z0-9]+$",
    )
    preview_ticket_create_owner: str = Field(
        default="", pattern=r"^$|^don:identity:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:devu/[A-Za-z0-9_-]+$",
    )
    ticket_reply_fixture: str = ""
    ticket_reply_token: str = ""
    preview_ticket_notes: bool = False
    local_ticket_replies: bool = False
    local_rev_replies: bool = False
    local_rev_aat: str = ""
    preview_rev_aat: str = ""
    preview_rev_next_aat: str = ""
    rev_aat_switch_before_seconds: int = Field(default=60, ge=1)
    agent_token: str = ""
    agent_id: str = ""
    webhook_id: str = ""
    webhook_secret: str = ""
    webhook_verify_key: str = ""
    agent_route: Literal["beta", "internal"] = "beta"

    @model_validator(mode="after")
    def validate_accounts(self):
        for user_id in self.staff_self_tokens:
            if not re.fullmatch(r"don:identity:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:devu/[A-Za-z0-9_-]+", user_id):
                raise ValueError("Staff self credentials require full Dev user DONs")
        for article_id in self.article_catalog:
            if not re.fullmatch(r"don:core:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:article/[A-Za-z0-9_-]+", article_id):
                raise ValueError("Article catalog requires full article DONs")
        accounts = self.configured_accounts
        if not self.production_read_only and any(not account.password_hash for account in accounts):
            raise ValueError("Configured preview accounts require a password hash")
        if self.production_read_only and any(account.role == "dev" and not account.password_hash for account in accounts):
            raise ValueError("Configured staff accounts require a password hash")
        for name in ("id", "username", "devrev_user_id", "conversation_id"):
            values = [value for account in accounts if (value := getattr(account, name)) is not None]
            if len(set(values)) != len(values):
                raise ValueError(f"Configured account {name} must be unique")
        return self

    @property
    def uses_devrev_conversations(self) -> bool:
        return self.mode in {"conversation-preview", "conversation-production"}

    @property
    def uses_configured_accounts(self) -> bool:
        return self.uses_devrev_conversations or self.mode == "ticket-local"

    @property
    def production_read_only(self) -> bool:
        return self.mode == "conversation-production"

    @property
    def production_chat_enabled(self) -> bool:
        return self.production_read_only and bool(
            self.agent_id and self.agent_token and self.conversation_token
            and self.webhook_id and self.webhook_secret
        )

    @property
    def configured_accounts(self) -> list[PreviewAccount]:
        if self.production_read_only:
            return [*self.preview_accounts, *self.production_accounts, *self.production_page_accounts]
        return self.preview_accounts

    @property
    def restaurant_aat(self) -> str:
        from helpsite.config import resolved_application_access_token

        return resolved_application_access_token()

    @property
    def production_rev_token(self) -> str:
        return self.production_rev_aat.get_secret_value() or self.restaurant_aat

    @property
    def tickets_enabled(self) -> bool:
        if self.production_read_only:
            return bool(self.production_rev_token)
        return self.mode == "demo" or bool(self.ticket_token and self.ticket_fixtures)

    def staff_identity_configured(self, account: PreviewAccount) -> bool:
        if self.staff_auth_mode == "self-token":
            token = self.staff_self_tokens.get(account.devrev_user_id)
            return bool(token and token.get_secret_value())
        return bool(self.staff_identity_token.get_secret_value())

    @property
    def ticket_creation_enabled(self) -> bool:
        return self.mode == "conversation-preview" and self.enabled and self.tickets_enabled and bool(
            self.preview_ticket_create_part and self.preview_ticket_create_owner
        )

    @property
    def ticket_replies_enabled(self) -> bool:
        allowed_mode = self.mode == "conversation-preview" or (
            self.mode == "ticket-local" and self.local_ticket_replies
        )
        return allowed_mode and self.enabled and self.tickets_enabled and bool(
            self.ticket_reply_fixture and self.ticket_reply_token
        )

    @property
    def ticket_notes_enabled(self) -> bool:
        return self.mode == "conversation-preview" and self.preview_ticket_notes and self.ticket_replies_enabled

    @property
    def enabled(self) -> bool:
        if self.production_read_only:
            accounts = self.configured_accounts
            return (
                os.environ.get("VERCEL_ENV") == "production"
                and bool(accounts)
                and all(
                    account.devrev_user_id.split(":")[2:4] == KON_JP_TENANT
                    and ((account.role == "rev" and account.conversation_id and self.production_rev_token)
                         or (account.role == "dev" and self.staff_enabled and account.password_hash
                             and self.staff_identity_configured(account)))
                    for account in accounts
                )
            )
        if self.mode == "demo":
            return not os.environ.get("VERCEL") and is_sqlite_database()
        if self.mode == "agent-preview":
            return os.environ.get("VERCEL_ENV") != "production" and not is_sqlite_database()
        if self.mode == "conversation-preview":
            return (
                os.environ.get("VERCEL_ENV") == "preview"
                and len(self.preview_session_key) >= 32
                and bool(self.preview_accounts and self.conversation_token)
                and all(account.conversation_id for account in self.preview_accounts)
            )
        if self.mode == "ticket-local":
            return (
                not os.environ.get("VERCEL") and not os.environ.get("VERCEL_ENV")
                and len(self.preview_session_key) >= 32 and bool(self.preview_accounts)
                and self.tickets_enabled
            )
        return False


@lru_cache
def settings() -> SupportSettings:
    return SupportSettings()
