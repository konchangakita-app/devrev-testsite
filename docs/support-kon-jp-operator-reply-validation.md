# kon-jp TKT-351のOP回答検証

2026-12-16（JST）。本番サイトでOPから公開回答を1件保存し、問い合わせ者EUの画面で表示されることを実HTTP・実API・ブラウザで確認した。

## 有効化範囲

- 対象: `TKT-351`（`don:core:dvrv-jp-1:devo/6M2YuzjOnn:ticket/351`）だけ。
- OP: `revu/KUZP2fJ5`。本人へのネイティブ共有をViewerからEditorへ変更。
- 問い合わせ者EU、担当Dev、Workspace、本文・公開区分は維持。
- `SUPPORT_OPERATOR_REPLIES_ENABLED=true`、`SUPPORT_OPERATOR_REPLY_TICKETS`はTKT-351の完全DONだけ。
- TKT-352/353の共有はViewerのまま。カスタマー起票・追加返信、社員認証は無効のまま。
- 検証対象のコード: `cb5d486ea294dc87167220f8e84086a88e4b747e`。設定反映デプロイ: `dpl_6rWxz6oumHDqWkKqYLtSZjij3F6X`、READY、production。

## 保存した回答

> 【デモ回答】
> お問い合わせありがとうございます。
> 記事Aは「お問い合わせ」ページの「お問い合わせの前に」から参照できます。「記事一覧を見る」を開き、「【初期確認】記事A：お問い合わせの準備」を選択してください。
> こちらはオペレーターからの公開回答の表示確認用です。

OPの本番サイトログイン後、実際の回答フォームに含まれるCSRF・送信ID・Workspaceを用いてPOSTした。サーバー資格情報による代理コメント作成ではなく、OP本人のRevセッションで保存された公開コメントである。保存された投稿者をAPIで照合した。

## セルフチェック結果

| 確認 | 結果 |
| --- | --- |
| OPのTKT-351回答フォームと送信ボタン | 表示・有効 |
| OPの公開回答POST | 303成功 |
| DevRevに保存された投稿者・公開範囲 | OP本人、external |
| 保存件数 | 1件 |
| 同一送信IDの再送 | 303、保存件数は1件のまま |
| OP側の返信表示 | 1件、「自分」と表示 |
| カスタマーEUのTKT-351 | 200、公開返信1件を表示 |
| カスタマー画面からOPとして送信 | 403 |
| 無関係なSIのTKT-351閲覧 | 404 |
| TKT-352/353の回答フォーム | 非表示 |
| TKT-351のフォームを他チケットへ送る改変 | 両方403 |
| 不正CSRF | 403 |
| TKT-352/353の共有 | Viewerを維持 |

OP・カスタマー双方のブラウザでも返信1件を確認した。カスタマー画面の投稿者ラベルは既存実装の「Revユーザー」で、保存実体はOP本人。通知・メール配送は検証対象外。

## 再確認と切り戻し

- OP: `/support/operator/?workspace=REV-1Fsq9ZcVN&ticket=TKT-351`
- カスタマーEU: `/support/customer/?workspace=REV-1Fsq9ZcVN&ticket=TKT-351`

OPの返信欄は引き続き利用できる。他のチケットを回答対象へ追加する場合は、ネイティブEditor共有とサイト許可リストの両方を設定する。

送信だけを止める場合は`SUPPORT_OPERATOR_REPLIES_ENABLED=false`で再デプロイする。ネイティブ権限も戻す場合は、TKT-351のOP共有をViewerへ戻す。保存済みの公開回答や既存の問い合わせ者を削除する必要はない。
