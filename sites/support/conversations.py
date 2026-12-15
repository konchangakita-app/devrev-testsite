"""Store support preview transcripts in their assigned DevRev Conversation."""

import json
import re
from collections.abc import Iterator
from datetime import datetime, timezone

import httpx
from fastapi import HTTPException

from .tickets import token_subject

REFERENCE = re.compile(r"kon-support/([a-f0-9]{32})/(input|result)")
ANSWER_LABEL = "kon-support-answered"
FAILURE_LABEL = "kon-support-failed"
TIMEOUT = "返答の待機時間を過ぎました。時間をおいてもう一度お試しください。"


class ConversationHistory:
    def __init__(self, token: str, conversation_id: str):
        self.conversation_id = conversation_id
        self.token_subject = token_subject(token)
        self.api = httpx.Client(
            base_url="https://api.devrev.ai",
            headers={"Authorization": f"Bearer {token}"},
            timeout=5,
        )

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.api.close()

    def request(self, method: str, target: str, **kwargs) -> dict:
        try:
            response = self.api.request(method, target, **kwargs)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            if method == "POST" and exc.response.status_code in {400, 409}:
                reference = kwargs["json"]["external_ref"]
                if any(entry.get("external_ref") == reference for entry in self.entries()):
                    raise HTTPException(409, "会話履歴に同じ項目があります。") from None
            raise HTTPException(502, "DevRevの会話履歴にアクセスできませんでした。") from None
        except (httpx.RequestError, ValueError):
            raise HTTPException(502, "DevRevの会話履歴にアクセスできませんでした。") from None

    def entries(self) -> Iterator[dict]:
        params = {"object": self.conversation_id, "visibility": "private", "limit": 100, "mode": "before"}
        for _ in range(4):
            data = self.request("GET", "/timeline-entries.list", params=params)
            for item in data.get("timeline_entries", []):
                if item.get("type") == "timeline_comment" and item.get("visibility") == "private" \
                        and item.get("object") == self.conversation_id and isinstance(item.get("body"), str):
                    yield item
            cursor = data.get("prev_cursor")
            if not cursor or cursor == params.get("cursor"):
                return
            params["cursor"] = cursor

    @staticmethod
    def session_conversation(entry: dict, account) -> str | None:
        try:
            record = json.loads(entry["body"])
            conversation = record["conversation"]
            if (
                record["owner"] == account.devrev_user_id
                and isinstance(conversation, str)
                and re.fullmatch(r"don:core:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:conversation/[A-Za-z0-9]+", conversation)
                and conversation.split(":")[2:4] == account.devrev_user_id.split(":")[2:4]
            ):
                return conversation
        except (ValueError, KeyError, TypeError):
            pass
        return None

    def sessions(self, account, *, include_configured: bool = True) -> list[str]:
        registered = []
        for entry in self.entries():
            if not include_configured and not self.is_registry_author(entry):
                continue
            if (entry.get("external_ref") or "").startswith("kon-support-session/"):
                conversation = self.session_conversation(entry, account)
                if conversation is not None:
                    registered.append((entry.get("created_date") or "", conversation))
        registered.sort(key=lambda session: session[0], reverse=True)
        configured = [account.conversation_id]
        if include_configured:
            configured.extend(account.conversation_ids)
        sessions = list(dict.fromkeys([*(conversation for _, conversation in registered), *configured]))
        # Numeric CONV identifiers also order older, manually configured sessions.
        if all(conversation.rsplit("/", 1)[-1].isdecimal() for conversation in sessions):
            sessions.sort(key=lambda conversation: int(conversation.rsplit("/", 1)[-1]), reverse=True)
        return sessions

    def is_registry_author(self, entry: dict) -> bool:
        author = entry.get("created_by")
        return bool(self.token_subject and isinstance(author, dict) and author.get("id") == self.token_subject)

    def session_for_submission(self, account, reference: str, *, trusted_registry: bool = False) -> str | None:
        for entry in self.entries():
            if entry.get("external_ref") == reference:
                if trusted_registry and not self.is_registry_author(entry):
                    raise HTTPException(409, "会話の作成予約を確認できませんでした。")
                conversation = self.session_conversation(entry, account)
                if conversation is not None:
                    return conversation
                raise HTTPException(503, "会話の作成結果を確認中です。時間をおいて履歴をご確認ください。")
        return None

    def create_session(
        self, account, submission: str, *, author_token: str | None = None, trusted_registry: bool = False,
    ) -> str:
        reference = "kon-support-session/" + submission
        existing = self.session_for_submission(account, reference, trusted_registry=trusted_registry)
        if existing is not None:
            return existing
        # The unique timeline reference claims this submission before creating a CONV.
        # A pending claim is retained after an ambiguous failure to prevent duplicates.
        claim = {
            "object": self.conversation_id, "type": "timeline_comment", "visibility": "private",
            "body_type": "text", "external_ref": reference,
            "body": json.dumps({"owner": account.devrev_user_id, "state": "creating"}),
        }
        try:
            reservation = self.request("POST", "/timeline-entries.create", json=claim)
        except HTTPException as exc:
            if exc.status_code == 409:
                existing = self.session_for_submission(account, reference, trusted_registry=trusted_registry)
                if existing is not None:
                    return existing
            raise
        reservation_id = (reservation.get("timeline_entry") or {}).get("id")
        if not isinstance(reservation_id, str) or not reservation_id.startswith(self.conversation_id + ":"):
            raise HTTPException(502, "会話の作成予約を確認できませんでした。")
        try:
            response = self.api.post("/conversations.create", json={
                "type": "support", "title": "サポートへのお問い合わせ",
            }, headers={"Authorization": f"Bearer {author_token}"} if author_token else None)
            response.raise_for_status()
            conversation = response.json()["conversation"]["id"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise HTTPException(502, "DevRevに会話を作成できませんでした。履歴をご確認ください。") from None
        completed = {"body": json.dumps({"owner": account.devrev_user_id, "conversation": conversation})}
        if self.session_conversation(completed, account) is None:
            raise HTTPException(502, "作成した会話を確認できませんでした。")
        try:
            response = self.api.post("/timeline-entries.update", json={
                "id": reservation_id, "type": "timeline_comment", "body_type": "text", **completed,
            })
            response.raise_for_status()
        except (httpx.HTTPError, ValueError):
            existing = self.session_for_submission(account, reference, trusted_registry=trusted_registry)
            if existing is not None:
                return existing
            raise HTTPException(502, "会話の保存結果を確認できませんでした。履歴をご確認ください。") from None
        return conversation

    def history(self) -> tuple[dict, dict]:
        inputs = {}
        results = {}
        for item in self.entries():
            match = REFERENCE.fullmatch(item.get("external_ref") or "")
            if match:
                turn_id, entry_type = match.groups()
                (inputs if entry_type == "input" else results)[turn_id] = item
        return inputs, results

    @staticmethod
    def age(item: dict) -> float:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(item["created_date"])).total_seconds()

    def turns(self, inputs: dict, results: dict) -> list[dict]:
        records = []
        for turn_id in sorted(inputs, key=lambda key: (inputs[key]["created_date"], key))[-100:]:
            item = inputs[turn_id]
            answer = results.get(turn_id)
            if answer:
                state = "answered" if ANSWER_LABEL in answer.get("labels", []) else "failed"
                text = answer["body"]
            elif self.age(item) >= 180:
                state, text = "failed", TIMEOUT
            else:
                state, text = "pending", None
            records.append({"message": item["body"], "state": state, "answer": text})
        return records

    def write(
        self, turn_id: str, kind: str, message: str, *, failed: bool = False,
        author_token: str | None = None, private_to: str | None = None,
    ) -> dict:
        payload = {
            "object": self.conversation_id,
            "type": "timeline_comment",
            "visibility": "private",
            "body_type": "text",
            "body": message,
            "external_ref": f"kon-support/{turn_id}/{kind}",
        }
        if kind == "result":
            payload["labels"] = [FAILURE_LABEL if failed else ANSWER_LABEL]
        headers = None
        if author_token:
            headers = {"Authorization": f"Bearer {author_token}"}
        if private_to:
            payload["private_to"] = [private_to]
        return self.request("POST", "/timeline-entries.create", json=payload, headers=headers)

    def finish(self, turn_id: str, message: str, *, failed: bool = False, private_to: str | None = None) -> None:
        inputs, results = self.history()
        if turn_id not in inputs or turn_id in results or self.age(inputs[turn_id]) >= 180:
            return
        try:
            self.write(turn_id, "result", message, failed=failed, private_to=private_to)
        except HTTPException as exc:
            if exc.status_code != 409:
                raise
