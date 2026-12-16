# kon-jp TKT-351のカスタマー追加返信検証

2026-12-16（JST）。カスタマーEUからTKT-351へ公開追加返信を1件保存し、OP画面で表示されることを本番HTTP・実API・ブラウザで確認した。

## 対象と設定

- 対象はTKT-351だけ。問い合わせ者のEU本人Revセッションで保存する。
- `SUPPORT_CUSTOMER_REPLIES_ENABLED=true`。
- `SUPPORT_CUSTOMER_WRITE_WORKSPACES`は初期Workspace `revo/1Fsq9ZcVN`の完全DONだけ。
- 新設の`SUPPORT_CUSTOMER_REPLY_TICKETS`は`don:core:dvrv-jp-1:devo/6M2YuzjOnn:ticket/351`だけ。空配列では全件拒否。
- 新規起票は無効。OPのEditor共有・TKT-351回答許可・保存済み公開回答は維持。
- 実装コミット: `73053e54afb59806c7d73e607fde3aaff3071286`。
- 検証デプロイ: `dpl_4KaUBLYbFZ76R9Xzsn4mfd6xCckh`、READY、production。

GitHubへのプッシュ後に自動デプロイが始まらなかったため、コミット済みコードをVercel CLIから直接デプロイし、本番エイリアスへの反映を確認した。新設定は新しいコードと合わせて反映した。

## 保存した追加返信

> 【デモ追加返信】
> ご案内ありがとうございます。記事Aを開けました。
> 追加で、問い合わせの対応状況はこの画面で確認すればよいでしょうか。
> こちらはカスタマーからの追加返信がオペレーター側にも表示されることを確認するためのデモです。

## 確認結果

| 確認 | 結果 |
| --- | --- |
| EUのTKT-351追加返信フォーム | 表示・有効 |
| フォームの実CSRF・送信ID・WorkspaceでPOST | 303成功 |
| DevRev保存主体・公開範囲 | EU本人、external |
| 保存件数 | 追加返信1件 |
| 同一送信ID・同一本文の再送 | 303、1件のまま |
| カスタマーの公開返信履歴 | OP回答1件と追加返信1件 |
| OPの公開返信履歴 | 追加返信を「お問い合わせ者」として表示 |
| OPの既存回答・TKT-351回答機能 | 保全 |
| TKT-352/353の追加返信フォーム | 非表示 |
| TKT-351のフォームを他チケットへ送る改変 | 両方403 |
| 不正CSRF／Workspace改変 | 403 |
| OPがカスタマーとして追加返信 | 403 |
| SIがTKT-351へ返信／閲覧 | 403／404 |
| 新規起票フォーム | 無効のまま |

ブラウザでもOPのTKT-351に追加返信が1件だけ表示され、既存OP回答と追加の回答フォームが残っていることを確認した。自動テストは114件成功。通知・メール到達は対象外。

## 再確認と切り戻し

- EU: `/support/customer/?workspace=REV-1Fsq9ZcVN&ticket=TKT-351`
- OP: `/support/operator/?workspace=REV-1Fsq9ZcVN&ticket=TKT-351`

追加返信を止める場合は`SUPPORT_CUSTOMER_REPLIES_ENABLED=false`、または`SUPPORT_CUSTOMER_REPLY_TICKETS=[]`で再デプロイする。OPの返信権限は独立して維持できる。対象を増やす場合も、本人の問い合わせ・公開範囲・Workspace照合に加えてチケット単位の許可を必要とする。
