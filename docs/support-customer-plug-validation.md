# カスタマー用PLuGの本番検証

2026-12-16（JST）。ユーザー指定により、JavaScriptから通常のPLuGチャットボタンを右下へ設置した。ページ内のチャット専用パネル・カスタムランチャーは外した。

- 本番: https://devrev-testsite.vercel.app/support/customer/
- 実装コミット: `eea7a3bfeee7bb55305b705cb61527fc135cbed4`
- 検証デプロイ: `dpl_AdUHReXwU6BuCpfr4VJ6VuBPnzQM`、READY、production。
- 公開設定: `SUPPORT_CUSTOMER_PLUG_ENABLED=true`、`SUPPORT_CUSTOMER_PLUG_APP_ID`は既存kon-jpのapp_idを利用。

## 表示と認証

EU／SIがログインしたお問い合わせページ・カスタマー向け記事ページに表示する。起動前にAATから5分の本人Revセッションを発行し、本人DON・組織・有効期限を検証する。ブラウザには短命セッションだけを渡す。PLuGの新規認証にPATを使用・保存していない。認証失敗時には匿名ウィジェットを起動しない。

SDKの標準ランチャーを有効化し、右・下に各20pxの余白を指定した。会話の表示文言・選択肢は既存kon-jp PLuG設定のまま。セッション録画は明示的に無効。新規チケット起票・Dev返信の有効化とは独立している。

## セルフチェック

| 確認 | 結果 |
| --- | --- |
| EU／SIの本人セッション | 200、各既存Rev DONと一致、短命 |
| 依頼中のuser_refを改変 | ログイン本人のまま |
| OPのセッション取得 | 403 |
| 未ログイン／ログアウト後のセッション取得 | 401 |
| 不正CSRF | 403 |
| キャッシュ | no-store、CORSによる外部公開なし |
| PCの標準ボタン | 右下48px、右・下各20px |
| PCでボタンをクリック | ウィジェットが画面内で開く |
| スマートフォン | 390×844、右下ボタンから全画面で開く、横はみ出しなし |
| 記事Aのページ | 本文と標準チャットボタンの両方を表示 |
| ログアウト | SDK終了、ボタン消失、再認証なしのトークン取得拒否 |
| 既存新規起票フラグ | 無効を維持 |
| 自動テスト | Python 124件、JavaScript 2件成功 |

本番のブラウザで標準ボタンの開閉と「チャットを開始」から既存フローの選択肢まで確認した。メッセージの実送信・配送・AI回答・OPへのチャット振り分けは未検証で、送信操作も行っていない。

SDKの初期化順・未初期化でのshutdown・本人認証失敗時の匿名起動防止はJS回帰テストで検証した。PCは通常のブラウザ表示、スマートフォンはモバイルUAを含むエミュレーションで確認した。

## 切り戻し

`SUPPORT_CUSTOMER_PLUG_ENABLED=false`で再デプロイすれば、標準ランチャーとトークン発行を停止できる。AAT・既存チケット・記事・OPのRev返信設定を削除する必要はない。

参照: [公式SDK設置](https://developer.devrev.ai/sdks/web/installation)、[本人認証](https://developer.devrev.ai/sdks/web/user-identity)、[SDKメソッド](https://developer.devrev.ai/sdks/web/methods)。
