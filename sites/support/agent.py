"""Opt-in DevRev agent transport and signed callback handling."""

import base64
import binascii
import json
import secrets
import re
import time
from datetime import datetime
from hmac import digest

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from shared.database import get_db

from .config import SupportSettings, settings
from .conversations import ConversationHistory
from .store import complete_turn

router = APIRouter()
FAILURE = "エージェントの処理に失敗しました。時間をおいてもう一度お試しください。"


def execute(cfg: SupportSettings, *, account_id: str, turn_id: str, message: str, conversation_id: str | None = None) -> None:
    if not (cfg.agent_token and cfg.agent_id and cfg.webhook_id and cfg.webhook_secret):
        raise ValueError("Incomplete agent configuration")
    prefix = "/internal" if cfg.agent_route == "internal" else ""
    response = httpx.post(
        f"https://api.devrev.ai{prefix}/ai-agents.events.execute-async",
        headers={"Authorization": f"Bearer {cfg.agent_token}"},
        json={
            "agent": cfg.agent_id,
            "event": {"input_message": {"message": message}},
            "session_object": account_id if not conversation_id else digest(account_id.encode(), conversation_id.encode(), "sha256").hex()[:32],
            "target": "webhook_target",
            "webhook_target": {"webhook": cfg.webhook_id},
            "client_metadata": {"turn_id": turn_id, "conversation_id": account_id, **({"support_conversation": conversation_id} if conversation_id else {})},
        },
        timeout=5.0,
    )
    response.raise_for_status()


def matches(provided: str, expected: str) -> bool:
    return bool(expected) and secrets.compare_digest(provided.encode(), expected.encode())


def check_event(headers, body: bytes, cfg: SupportSettings) -> dict:
    signature = headers.get("x-devrev-signature", "")
    try:
        key = base64.b64decode(cfg.webhook_secret, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(503, "Invalid webhook signing configuration") from None
    mac = base64.b64encode(digest(key, body, "sha256")).decode()
    signed = bool(key) and matches(signature, mac)
    verify_key = matches(headers.get("x-api-key", ""), cfg.webhook_verify_key)
    if not signed and not verify_key:
        raise HTTPException(403)
    try:
        event = json.loads(body)
        timestamp = datetime.fromisoformat(event["timestamp"])
        if timestamp.tzinfo is None or abs(time.time() - timestamp.timestamp()) > 300:
            raise ValueError
    except (TypeError, ValueError, KeyError, OverflowError):
        raise HTTPException(400, "Invalid webhook event") from None

    payload = event.get("payload", event)
    if not isinstance(payload, dict):
        raise HTTPException(400, "Invalid webhook payload")
    webhook_id = event.get("webhook_id", payload.get("webhook_id"))
    if payload.get("type") == "verify":
        # Registration can verify before DevRev has returned the webhook ID.
        if (not signed and not (verify_key and not key)) or (cfg.webhook_id and webhook_id != cfg.webhook_id):
            raise HTTPException(403)
    elif not signed or not cfg.webhook_id or webhook_id != cfg.webhook_id:
        raise HTTPException(403)
    return payload


def receive(db: Session | None, payload: dict, cfg: SupportSettings) -> dict:
    if payload.get("type") == "verify":
        verify = payload.get("verify")
        challenge = verify.get("challenge") if isinstance(verify, dict) else None
        if not isinstance(challenge, str) or not challenge or len(challenge) > 512:
            raise HTTPException(400, "Invalid verification challenge")
        return {"challenge": challenge}

    event = payload.get("ai_agent_response")
    if payload.get("type") != "ai_agent_response" or not isinstance(event, dict):
        raise HTTPException(400, "Invalid agent event")
    metadata = event.get("client_metadata")
    if not isinstance(metadata, dict) or event.get("agent") != cfg.agent_id:
        raise HTTPException(400, "Invalid agent event")
    turn_id = metadata.get("turn_id")
    account_id = metadata.get("conversation_id")
    if (
        not isinstance(turn_id, str) or not re.fullmatch(r"[a-f0-9]{32}", turn_id)
        or not isinstance(account_id, str) or len(account_id) != 32
        or event.get("session_object") != (digest(account_id.encode(), metadata["support_conversation"].encode(), "sha256").hex()[:32] if isinstance(metadata.get("support_conversation"), str) else account_id)
    ):
        raise HTTPException(400, "Invalid conversation reference")

    kind = event.get("agent_response")
    if kind in {"progress", "suggestions"}:
        return {"ok": True}
    failed = kind == "error"
    answer = FAILURE if failed else event.get("message")
    if kind not in {"message", "error"} or not isinstance(answer, str) or not answer.strip():
        raise HTTPException(400, "Unsupported agent response")
    answer = answer[:16000]

    if cfg.uses_devrev_conversations:
        account = next((item for item in cfg.configured_accounts if item.id == account_id), None)
        if account is None:
            raise HTTPException(404)
        if cfg.production_read_only:
            if not cfg.production_chat_enabled or metadata.get("support_conversation") is not None:
                raise HTTPException(404)
            with ConversationHistory(cfg.conversation_token, account.conversation_id) as history:
                history.finish(turn_id, answer, failed=failed, private_to=account.devrev_user_id)
            return {"ok": True}
        selected = metadata.get("support_conversation") or account.conversation_id
        with ConversationHistory(cfg.conversation_token, account.conversation_id) as registry:
            if selected != account.conversation_id and selected not in registry.sessions(account):
                raise HTTPException(404)
        with ConversationHistory(cfg.conversation_token, selected) as history:
            history.finish(turn_id, answer, failed=failed)
    else:
        complete_turn(db, turn_id, account_id, cfg.mode, "failed" if failed else "answered", answer)
    return {"ok": True}


def webhook_db():
    if settings().uses_configured_accounts:
        yield None
    else:
        yield from get_db()


@router.post("/webhooks/devrev")
async def webhook(request: Request, db: Session | None = Depends(webhook_db)):
    cfg = settings()
    production_callback = cfg.production_read_only and bool(cfg.webhook_secret or cfg.webhook_verify_key)
    if not cfg.enabled or (cfg.mode not in {"agent-preview", "conversation-preview"} and not production_callback):
        raise HTTPException(404)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 256_000:
            raise HTTPException(413)
    payload = check_event(request.headers, bytes(body), cfg)
    return await run_in_threadpool(receive, db, payload, cfg)
