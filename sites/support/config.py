import os
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

from shared.settings import REPO_ROOT, is_sqlite_database


class SupportSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_prefix="SUPPORT_", extra="ignore"
    )

    mode: Literal["disabled", "demo", "agent-preview"] = "disabled"
    ticket_token: str = ""
    ticket_fixtures: str = ""
    agent_token: str = ""
    agent_id: str = ""
    webhook_id: str = ""
    webhook_secret: str = ""
    webhook_verify_key: str = ""
    agent_route: Literal["beta", "internal"] = "beta"

    @property
    def tickets_enabled(self) -> bool:
        return self.mode == "demo" or bool(self.ticket_token and self.ticket_fixtures)

    @property
    def enabled(self) -> bool:
        if self.mode == "demo":
            return not os.environ.get("VERCEL") and is_sqlite_database()
        if self.mode == "agent-preview":
            return os.environ.get("VERCEL_ENV") != "production" and not is_sqlite_database()
        return False


@lru_cache
def settings() -> SupportSettings:
    return SupportSettings()
