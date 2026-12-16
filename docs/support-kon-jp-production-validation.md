# kon-jp 本番サイト公開検証

2026-12-16（JST）。ページ・Workspace・記事閲覧を本番で有効化し、3会員の実HTTPログインとDevRev実APIによる本文表示・検索・範囲外拒否を確認した。

- 本番入口: https://devrev-testsite.vercel.app/support/
- 実装コミット: `d0bcd62d84bd04e05ba48f1f0f6c33e71e34ce72`
- 検証対象デプロイ: `dpl_J6MsoP4s2pZ2BxrkmVPekkTeXKmZ`、READY、production。標準本番エイリアスへの割り当て完了。
- 従来デプロイ: `dpl_2U7FvGocguh5KBG2inC84EFPFxTv`。既存16会員と既存のアカウント・機密環境変数を保全した。

## ログイン

| ユーザー名 | ページ | 記事 |
| --- | --- | --- |
| konchangakita+eu@gmail.com | `/support/customer/` | A |
| konchangakita+si@gmail.com | `/support/customer/` | A |
| konchangakita+op@gmail.com | `/support/operator/` | A・B |

会員DBへ3件追加し、指定のRev IDと照合した。管理者権限は付与していない。既存のPREVIEW_ACCOUNTSとPRODUCTION_ACCOUNTSは機密設定のため読み戻せず、上書きしない追加設定`SUPPORT_PRODUCTION_PAGE_ACCOUNTS`を使用する。全設定を横断してID・ユーザー名・Rev ID・Conversation IDの重複を拒否する。

新3会員の個別パスワードはmacOSキーチェーンのサービス名`devrev-testsite-support-pilot`に保存した。アカウント名は各メールアドレス。キーチェーンアクセスでサービス名を検索して参照できる。既存の招待制限を維持し、専用招待URLも同サービスのアカウント名`support-site-access`に保存した。最初はこのURLで入り、その後サポートのログインフォームを利用する。パスワード・招待トークン・資格情報はGitや記録に含めない。

現在の本番モードに必要な専用の空のsupport Conversationを3件作成し、各本人のRevセッションで設定した。eu=CONV-214、si=CONV-215、op=CONV-216。チケットやメッセージは作成していない。

## 確認結果

| 確認 | EU | SI | OP |
| --- | --- | --- | --- |
| 正しいパスワードでログイン | 303成功 | 303成功 | 303成功 |
| 間違ったパスワード | 401 | 401 | 401 |
| 自分の業務ページ | 200 | 200 | 200 |
| 他方の業務ページ | 403 | 403 | 403 |
| 記事一覧 | Aのみ | Aのみ | A/B |
| 記事A本文 | 200、合成本文確認 | 200、合成本文確認 | 200、合成本文確認 |
| 記事B本文 | 404 | 404 | 200、合成本文確認 |
| 内部ART-148の直接URL | 404 | 404 | 404 |
| Bの本文マーカー検索 | 非表示 | 非表示 | 表示 |

招待Cookieのないアクセスは403、招待リンクでの初回入場は302。その後、実際のログインフォームのCSRF値と本番Cookieを使って確認した。本文の見出し・リスト、no-store、署名付きダウンロードURLがHTMLへ出ないことも確認した。ブラウザ操作ではなく、本番HTTPと接続先実APIを使った検証である。ローカルの自動テストは109件すべて成功した。

本番に登録されているRev認証・ディレクトリ資格情報を用いた実サイトの成功を確認した。既存機密値のエクスポートや期限の読み戻しは行っていない。

## 初回公開時点の有効範囲と残件

ページ・Workspace・記事閲覧のみ有効。新ページのチケット読み取り、新規起票、追加返信、オペレーター回答、社員ログインは無効。既存supportの設定は保全した。通知・メール到達は今回の検証対象外。

次は、専用検証チケット、OPへのネイティブ共有、起票先Part／Owner、書き込み資格情報と許可範囲を確定し、チケット機能を段階的に有効化する。Dev認証方式と解除反映時間の運用検討は引き続き後続事項。

切り戻す場合は`SUPPORT_PAGE_SHELLS_ENABLED`、`SUPPORT_PAGE_WORKSPACES_ENABLED`、`SUPPORT_ARTICLES_ENABLED`をfalseにして再デプロイする。既存会員・既存機密値は上書きせず、新規の会員やDevRev記事を削除しない。

## 後続のチケット有効化

デモチケットTKT-351〜353の本人・共有先読み取りを有効化した。TKT-351だけはOP本人のEditor共有と回答許可リストを設定し、公開回答1件の保存・顧客側表示・重複防止・範囲外拒否を本番で検証済み。[OP回答検証](support-kon-jp-operator-reply-validation.md)を参照。顧客起票・追加返信と社員認証は引き続き無効。

## TKT-351の双方向返信

OPの回答に続けて、カスタマー本人の公開追加返信を1件保存し、OP画面で「お問い合わせ者」の投稿として表示されることを確認した。TKT-351だけを新しいCUSTOMER_REPLY_TICKETSで許可。新規起票は引き続き無効。[カスタマー追加返信検証](support-kon-jp-customer-reply-validation.md)を参照。
