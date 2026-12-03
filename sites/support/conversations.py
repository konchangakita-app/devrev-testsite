"""Store support preview transcripts in their assigned DevRev Conversation."""

import json
import re
from collections.abc import Iterator
from datetime import datetime, timezone

import httpx
from fastapi import HTTPException

REFERENCE = re.compile(r"kon-support/([a-f0-9]{32})/(input|result)")
ANSWER_LABEL = "kon-support-answered"
FAILURE_LABEL = "kon-support-failed"
TIMEOUT = "返答の待機時間を過ぎました。時間をおいてもう一度お試しください。"


class ConversationHistory:
    def __init__(self, token: str, conversation_id: str):
        self.conversation_id = conversation_id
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

    def sessions(self, account) -> list[str]:
        sessions = [account.conversation_id, *account.conversation_ids]
        for entry in self.entries():
            if entry.get("external_ref", "").startswith("kon-support-session/"):
                try:
                    record = json.loads(entry["body"])
                    if record["owner"] == account.devrev_user_id and record["conversation"].split(":")[2:4] == account.devrev_user_id.split(":")[2:4]:
                        sessions.append(record["conversation"])
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
        return list(dict.fromkeys(sessions))

    def create_session(self, account, submission: str) -> str:
        reference = "kon-support-session/" + submission
        for entry in self.entries():
            if entry.get("external_ref") == reference:
                record = json.loads(entry["body"])
                if record["owner"] == account.devrev_user_id:
                    return record["conversation"]
                raise HTTPException(409, "会話を作成できませんでした。")
        # Persist the association in the user's original private Conversation.
        try:
            response = self.api.post("/conversations.create", json={
                "type": "support", "title": "サポートへのお問い合わせ",
                "external_ref": reference + "/" + account.devrev_user_id,
            })
            response.raise_for_status()
            conversation = response.json()["conversation"]["id"]
        except (httpx.HTTPError, ValueError, KeyError):
            raise HTTPException(502, "DevRevに会話を作成できませんでした。") from None
        if not re.fullmatch(r"don:core:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:conversation/[A-Za-z0-9]+", conversation) or conversation.split(":")[2:4] != account.devrev_user_id.split(":")[2:4]:
            raise HTTPException(502, "作成した会話を確認できませんでした。")
        self.request("POST", "/timeline-entries.create", json={
            "object": self.conversation_id, "type": "timeline_comment", "visibility": "private",
            "body_type": "text", "external_ref": reference,
            "body": json.dumps({"owner": account.devrev_user_id, "conversation": conversation}),
        })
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

    def write(self, turn_id: str, kind: str, message: str, *, failed: bool = False) -> None:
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
        self.request("POST", "/timeline-entries.create", json=payload)

    def finish(self, turn_id: str, message: str, *, failed: bool = False) -> None:
        inputs, results = self.history()
        if turn_id not in inputs or turn_id in results or self.age(inputs[turn_id]) >= 180:
            return
        try:
            self.write(turn_id, "result", message, failed=failed)
        except HTTPException as exc:
            if exc.status_code != 409:
                raise
