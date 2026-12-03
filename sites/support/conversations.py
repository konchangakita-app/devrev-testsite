"""Store support preview transcripts in their assigned DevRev Conversation."""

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
