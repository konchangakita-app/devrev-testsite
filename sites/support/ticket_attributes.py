"""Display every field from the authorized reader's ticket response."""

from dataclasses import dataclass
import json


@dataclass(frozen=True)
class TicketAttribute:
    key: str
    label: str
    value: str
    structured: bool


LABELS = {
    'display_id': 'チケット番号', 'title': '件名', 'body': 'お問い合わせ内容',
    'state_display_name': '状態', 'state': '状態コード', 'stage': 'ステージ',
    'priority': '優先度', 'severity': '重要度', 'owned_by': '担当者',
    'reported_by': '問い合わせ者', 'group': '担当グループ', 'account': 'アカウント',
    'rev_org': 'ワークスペース', 'applies_to_part': '対象製品・機能',
    'created_date': '作成日時', 'modified_date': '更新日時',
    'created_by': '作成者', 'modified_by': '更新者', 'closed_date': '完了日時',
    'source_channel': '流入チャネル', 'custom_fields': 'カスタム属性',
    'tags': 'タグ', 'shared_with': '共有先', 'attachments': '添付ファイル',
    'id': 'DevRev ID', 'id_v1': 'DevRev ID（v1）', 'type': '種別',
    'is_frozen': '凍結状態', 'custom_schema_fragments': 'カスタムスキーマ',
    'stock_schema_fragment': '標準スキーマ', 'external_ref': '外部参照',
}


def ticket_attributes(work: dict) -> tuple[TicketAttribute, ...]:
    """Keep unknown fields and complete nested values; rendering escapes all strings."""
    keys = [key for key in LABELS if key in work]
    keys.extend(sorted(key for key in work if key not in LABELS))
    return tuple(
        TicketAttribute(
            key=key, label=LABELS.get(key, key),
            value=work[key] if isinstance(work[key], str) else json.dumps(
                work[key], ensure_ascii=False, indent=2, sort_keys=True,
            ),
            structured=isinstance(work[key], (dict, list)),
        ) for key in keys
    )
