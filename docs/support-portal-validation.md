# 標準ポータル・PLuG・通知の検証

検証日: 2026-12-15（JST）
対象: テスト組織 `kon-testtest-111`。本番・サイト実装・デプロイは変更していない。
[Workspace・共有検証](support-workspace-sharing-validation.md)に続く標準画面の確認。

## 結論

**問い合わせ者ではないRevでも、チケット共有によって標準ポータルと標準PLuGで閲覧・返信できた。実際の投稿者もRev本人だった。**

ただし、Revの公開返信後に `needs_response` がtrueへ変化した。コメントできることだけで、運営側の回答として通知・要応答・SLAの処理まで成立するとは判断しない。通知は利用者から「両方とも未着」と報告があり、原因は未確定。追加の受信確認は現段階では不要としている。

## 標準ポータル

ユーザー本人が既存Rev `kon-111`（`REVU-1H2O2q5Ie`）でメール認証ログインした。検証用ブラウザと通常Chromeは別セッションだったため、通常Chromeのログイン済みタブで確認した。認証コード・Cookie・トークンはGitへ記録しない。

専用TKT-118を、同じDefault Workspaceの別の架空Rev `REVU-1GtVXmnN9` からの問い合わせとして作成した。架空Revに連絡先は設定していない。Ownerは社内Devで維持した。

| 条件 | 結果 |
| --- | --- |
| 共有前 | All Ticketsは12件。TKT-118は非表示 |
| kon-111へ個別Editor共有 | All Ticketsは13件となりTKT-118を表示。My Ticketsは12件のまま |
| 詳細 | 件名・本文・返信欄を表示。専用の内部メモは非表示 |
| 標準返信欄から送信 | 検証返信を送信できた |
| 再読み込み | 返信は残り、内部メモの検証マーカーは非表示 |
| 共有解除後 | TKT-118は一覧から消え、本人問い合わせTKT-119は表示される |

Dev資格情報で再取得し、公開コメントのcreated_byがkon-111のRev DON、visibilityがexternalであることを照合した。Reported byは架空問い合わせ者1名のままだった。標準画面の本文はMarkdownの括弧エスケープを含むため、保存形式を考慮して比較した。

内部メモはDevで作成・取得できる対照を用意した。今回の画面検証は通常表示の非表示確認であり、検索・添付・AI回答を含む全経路の確認ではない。

## 標準PLuG

ローカル一時ページで公式Web SDKを初期化し、架空オペレーターRev `REVU-DC3VqKdW` に5分の本人セッションを渡した。AATはサーバーのメモリ内に保持した。一時ページは標準PLuGを表示するためだけに使用し、独自チケットUIは実装していない。

顧客AのWorkspaceとRevグループ共有を設定したTKT-116が「最近のチケット」「チケット」一覧に表示された。詳細から返信し、サーバーで検証マーカーの返信が1件、実投稿者が対象Rev、visibilityがexternalであることを確認した。

標準PLuG・ポータルの返信と、APIからの公開返信はいずれもpanelsがcustomer_chat、collectionsがdiscussionsだった。通知未着を単純に「内部ディスカッションへ保存したため」とは説明できない。標準画面の内部通信の発見を、独自UIからの正式利用契約とは扱わない。

## 通知・要応答状態

ユーザー指定の既存テスト受信箱を持つkon-111を問い合わせ者として、専用TKT-119を作成した。受信先の付け替えや他の利用者のアドレス登録は行っていない。

| 操作 | 保存結果 | needs_responseの観測 |
| --- | --- | --- |
| チケット作成 | Reported byはkon-111 | false |
| Dev公開返信「DEV CONTROL」 | Dev本人名義、external | 取得直後はfalse |
| Dev内部メモ | internalで別に保存 | 公開通知との対照 |
| 共有Rev公開返信「REV OPERATOR」 | `REVU-DC3VqKdW`本人名義、external | 取得直後はfalse、後続の再取得でtrue |

状態変化には非同期処理が含まれる。既存自動化・製品処理のどちらが変更したかはログ照合していない。Rev返信を運営側の応答として処理できるかは、SLAや状態遷移と併せて確認する必要がある。

受信箱所有者からはDev・Revのどちらも「まだ届いていない」と報告された。配送ログ・バウンス・最終到達は未確認であり、メール送信失敗やRevだけの制限と断定しない。

対象組織を読み取り確認した結果、Email IntegrationとConvergenceはactive、is_email_default_channelはfalse、enable_bot_replies_emailsはtrue、通知送信元はDevRev既定、Convergenceの状態変更通知は有効だった。これらは個々のメールが送信された証拠ではない。設定の秘密値・実アドレスはGitに保存せず、設定変更は行っていない。

## API契約と構築範囲

Beta APIリファレンスのサンプルも `https://api.devrev.ai/works.update` を使用する。BetaのドキュメントURLと `/beta/` 呼出パスは別物であり、以前の `/beta/works.update` の404はBeta機能の不在を証明しない。

公開works.updateへのshared_with指定は実測で拒否され、共有設定には内部works.updateを使用した。独自画面での自動共有・Rev本人の一覧／詳細取得は、正式提供経路の確認を残す。一方、標準画面による閲覧・返信は今回実測済み。

構築候補は、Revオペレーターの「共有チケットの閲覧・公開返信」を最小機能とし、Owner・状態管理は社内Devが担う構成。要応答・通知・SLAは別途検証し、確認前に通常のサポートエージェントと同等とは扱わない。独自回答ページは正式APIと必要業務操作の確定後に実装する。

## 後片付け

- TKT-118とTKT-119の一時共有を解除し、再取得確認した。
- 通知検証で追加したオペレーターのAccount所属を解除した。
- Default Workspaceへの直接の関連付け追加は拒否されたため、通知比較では親Accountに関連付けた。通常のWorkspace所属追加と区別する。
- 一時PLuGサーバーを停止し、TKT-116の共有・Revグループ所属・追加Account／Workspace所属を解除した。
- 架空チケット・問い合わせ者・コメントは検証記録として残した。
- 既存kon-111の所属・メールアドレス、組織の通知設定、本番は変更していない。

## 参考

- [アクセス計画書](support-access-plan.md)
- [Workspace・Rev共有検証](support-workspace-sharing-validation.md)
- [公式PLuGユーザー識別](https://developer.devrev.ai/sdks/web/user-identity)
- [公式PLuGメソッド](https://developer.devrev.ai/sdks/web/methods)
- [Beta Update Work](https://developer.devrev.ai/beta/api-reference/works/update)
- [Customer email notifications](https://support.devrev.ai/en-US/devrev/article/bdTvezeR-customer-email-notifications)
- [Email integration setup](https://support.devrev.ai/en-US/devrev/article/6wKevq_g-email-integration-setup)
