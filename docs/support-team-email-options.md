# 対応チームへのメール通知：標準機能と直接送信の調査

調査日：2026-12-21。対象：kon-jp。ユーザー指示により設定変更・メール送信・チケット作成・追加返信・ワークフロー作成なし。今回の実API呼び出しは読み取りGETのみ。アプリ内通知は参考記録とし、メール配送成功の根拠にしない。

ユーザーが意図する「チーム」は、設定 > チームのTeam機能。以下の「担当グループ通知」は比較対象として区別する。Groupの割り当て通知をTeam機能自体のメール通知仕様として扱わない。

## DevRevのTeam機能を指定した追加確認

### 現在のkon-jpで見えた機能範囲

設定 > チームを本人の既存ログインで閲覧。アクティブ0、アーカイブ済み0。作成フォームを開いて項目だけ確認し、入力・作成せずキャンセルした。

| 項目 | 画面で確認した内容 |
| --- | --- |
| 基本設定 | チーム名、キー、詳細、公開範囲 |
| 階層 | 親チーム。設定共有のための入れ子構造という説明 |
| メンバー | チームメンバーの指定。未保存フォームでは現在の本人が表示された |
| 課題 | 有効、切り替え不可 |
| スプリント／ロードマップ | 有効／無効の切り替え欄あり。今回は変更なし |
| チケット／会話 | **どちらも「近日公開」表示。現在の作成画面では選択できない** |
| 共通の通知先メール | 作成画面に専用項目なし |

これは2026-12-21のkon-jpでの画面表示であり、すべての組織の展開状況を断定しない。画面の説明が例に「サポート」を含むことだけをもって、サポートチケット向け機能が現在利用可能とは判断しない。

### APIスキーマとの照合

- Teamは名前・キー・説明・アイコン・enabled_features、関連GroupとSpaceを持つ独立オブジェクト。Groupだけと同一のオブジェクトではない。
- `TeamsCreateRequest.group`は既存Groupとの関連付けに使う。Teamの所属・作業領域の関係をGroup／Spaceと一緒に管理する構造が確認できる。
- Teamのenabled_features定義にはissue、ticket、conversation、sprint、enhancementがある。ただし、**スキーマにticket／conversationの列挙値が存在することと、現行UIで利用できることは別**。未提供UIの制限をAPIで迂回して有効化する試験は行っていない。
- Teamの標準オブジェクト定義と作成・更新スキーマに、共通の通知先メールアドレス・メール配信リストの専用欄は見つからない。
- `teams.list`をフィルターなし、is_archived=false、is_archived=trueで再取得。すべてteams=[]、next_cursorなし。設定画面の0件と一致した。Teamが未作成なので、既存Team宛の通知実測はできていない。
- 前節までに取得済みのSend Notificationのreceiversはdevu/group型。team型を直接受け取るスキーマではない。Teamから関連Groupへ対応付けて通知する設計と、Teamそのものへ直接メール送信する機能を区別する。

### Teamとしてのメール通知の判断

現在確認した範囲では、「Teamを作成すれば、チケット作成・顧客返信のメールがTeam全員または共通アドレスへ標準で届く」という仕様は確認できない。少なくともkon-jpのTeam作成画面ではチケット／会話が近日公開のため、その前提で標準通知の到達を約束しない。

当面のサポート通知を設計する場合、担当Groupと本人設定を使う標準通知か、ワークフローから共通アドレスへ直接送る構成が別途必要になる。後者の宛先と対応Teamの関係を持たせることは設計候補だが、自動連携済みではない。Team作成・機能有効化・所属変更・通知変更・送信は一切実行していない。

公式の[July 2026リリースノート](https://support.devrev.ai/en-US/devrev/article/YpDY3bMN-july-2026)はTeam Spacesを、チーム単位のビュー・データ・設定とIssues／Sprints／Roadmapの作業領域として説明する。検索インデックスで本文照合。記事の「Teams for Build」参照先をブラウザから確認しようとした際は、現在のRevログインではAccess deniedとなったため停止した。権限変更やログイン切り替えによる取得はしていない。メール通知について書かれていない点を、通知機能が絶対に存在しないという証明にはしない。

追加のAPI定義参照：devrev/gateway、49c03d42a211ba4f460f2243736380d7b05dee64、apiv2/archetype.gen.protoのTeam、apiv2/teams/teams.proto。実際の設定画面・実API結果と、現行ソースの補足を区別した。

## 結論

| 方法 | 宛先 | 確認結果 | kon-jpの現在の状態 |
| --- | --- | --- | --- |
| 標準の担当グループ通知 | 対象となるDevグループメンバーの各メールアドレス | 対象イベント・割り当て方・本人の通知設定に依存。グループ共通メールアドレス宛の送信とは異なる | AccountA-1の所属者はdevu/3のみ。グループ割り当てのメール設定はON、顧客メッセージのメール設定はOFF（直前の本人UI照合） |
| Team／Groupの共通メールアドレス設定 | 例：support-team@example.com | 調査した標準作成・更新スキーマに、通知先メールアドレスの専用項目なし | teams.listは0件。group/10にもメール欄なし。標準機能として設定可能とは確認できない |
| ワークフローのSend Notification | Devユーザー／グループのID | 実APIでreceiversはdevu/group ID配列。任意メールアドレスを直接指定する操作ではない | ネイティブ操作として存在。直接メール送信の代用品とは扱わない |
| Send Customized Emails（SendGrid） | メールアドレスの文字列配列 | 公式資料と実装定義で、固定エイリアスを宛先に直接メール送信できる構成を確認 | インストール済みだがdraft。現状で利用可能・配送成功とはいえない。SendGrid接続・送信元の準備と有効化が必要 |
| Email IntegrationのSend Email | Dev／RevユーザーのID配列 | 実APIでto_emailsはrevu/devu。生のエイリアス文字列をそのまま指定する入力ではない | Integrationはinactive。操作定義はGETできたが、operations.listのnamespace検索では0件。利用可能と断定しない |

固定エイリアスへの社内メール連絡を個人別の通知設定から切り離したい場合、Send Customized Emails等の直接メール送信ノードが候補になる。これは顧客へ公開返信を追加して標準通知を誘発する方式ではない。メールエイリアスからチーム各員への配信はメールサービス側の配信リスト設定に依存する。

## 標準のチーム通知

公式Routingは割り当て通知について次を説明する。

- グループのみ割り当て：グループメンバーが通知対象。
- 個人のみ、またはグループと個人の両方を割り当て：その個人が通知対象。
- グループ／個人の変更で、旧担当者側の通知が削除され、新しい担当先へ切り替わる。

これは通知対象者のルールであり、全員へのメール到達を保証する説明ではない。また、割り当てのルールから「すべての顧客追加返信がグループ全員へメール送信される」とは推論しない。顧客返信・コメント・割り当ては通知タイプが分かれ、各受信者のメール設定や購読等を確認する必要がある。公式Updatesは重要／未読通知のメールについて約5分の遅延を説明している。

実APIによる現状の照合：

- `groups.get`：group/10はAccountA-1、member_type=dev_user、type=static。
- `groups.members.list`：所属者はdevu/3（konchangakita@gmail.com）の1人、次ページなし。
- `works.get`：TKT-358はgroup/10、個人所有者はUnassigned。TKT-357と365はdevu/3が所有者で、担当グループ指定なし。
- よってTKT-365の顧客返信試験は、対応チーム全体へのメール試験ではなく個人担当者への試験だった。今回、グループへの変更や再割り当てはしていない。
- devu/3の顧客メッセージ向けメールOFF、個人／グループ割り当てメールONは直前の本人UIによる確認。今回は別人のPATで本人設定を読めたという主張に置き換えない。また、これらの値は過去に変更された現行値で、製品の初期値ではない。

## Team／Groupと共通アドレス

DevRevのTeamオブジェクトと、担当先に使うGroupは区別する。

- `teams.list?limit=100`：teams=[]、次ページなし。kon-jpにTeamレコードは返らなかった。
- 現行のTeamsCreateRequest／TeamsUpdateRequestとGroupsCreateRequest／GroupsUpdateRequestを照合。名前・説明・関連グループ・機能等のフィールドはあるが、標準の通知先メールアドレス専用欄は見つからない。
- `groups.get`で取得したAccountA-1にも共通メールアドレス欄なし。
- カスタムフィールドへメール文字列を格納しても、自動配信機能になるという根拠はない。実現するなら、その値を読んで送信する別の処理が必要。
- Email IntegrationのPrimary／Additional support emailsは受信用窓口や送信元の設定であり、対応チーム宛の通知先欄として扱わない。

以上は調査したAPIスキーマ・実データの範囲での結論であり、すべての非公開拡張機能まで不存在を証明したものではない。

## ワークフローからの直接メール送信

### Send Customized Emails

公式資料は、SendGridのMail Send権限を持つ接続、送信元、Recipient emails、件名・本文またはテンプレートを設定してWorkflow Builderから送信する構成を説明する。

実API：

- `snap-ins.list`および`snap-ins.get`でSend Customized Emailsのstatus=draftを確認。
- インストールID：snap_in/7e0ec278-2a0e-430c-a03f-7c4bd9ea97ce。保存バージョン0.0.6、slug=send-emails。
- 操作名send_emailsが定義されているが、ドラフトの操作にはreferenceがない。namespace=send-emailsの`operations.list`も0件。現在アクティブな送信ノードとして利用できるとは扱わない。
- 共有パッケージの`snap-in-versions.get`は外部Dev組織のDONとして403。迂回せず停止し、公式資料とリポジトリのmanifestを補助証拠にした。保存バージョン0.0.6と現行ソースの完全一致は未確認。
- 現行manifestのto_emailsはarray/base_type=text。DevRevユーザーIDへの変換なしで、宛先に固定メールアドレスを指定できる定義。sendgrid_api_key接続を要求する。秘密値の読み取り・接続作成・有効化・実送信はしていない。

次に実送信を試す場合の構成案は「新規チケット／顧客公開返信の検知→Brand Test・対応グループ等で対象を限定→固定の社内エイリアスへ送信」。返信イベントでは顧客Revからの投稿を条件にし、OP・CX・WFの自動返信を再び通知起点に含めない設計が必要。現段階では設計候補であり、フロー未作成・送信未検証。

### Email IntegrationのSend Email

- `snap-ins.get`：status=inactive、バージョン0.0.159。
- 保存操作referenceから取得したIDに対し、`operations.get`は200。入力to_emails/cc_emailsはarray/base_type=id、id_type=[revu, devu]。group型や生のメールアドレス文字列を入力するスキーマではない。
- 接続定義はdmarc必須、種類はDomain verification／Google email／Outlook。送信元from_emailはenum。
- 任意エイリアスをRev等として登録して送る方式は、受信者レコードや可視性への影響を伴う別案であり、今回作成・検証していない。固定宛先の社内通知には、文字列アドレス対応ノードの方が用途を説明しやすい。
- 保存されたenable_bot_replies_emails=falseも確認。inactiveな設定を全標準通知の実効状態とは扱わない。また、SendGrid専用Snap-inまでこのフラグが支配するとは確認していない。

### Send Notificationとの区別

`operations.get`でnativeのdevrev.send_notificationを確認。receiversはarray/base_type=id、id_type=[devu, group]。メール宛先・送信元・メール配信チャネルの指定欄はない。この操作の成功を固定エイリアスへのメール送信成功として報告しない。

## セルフチェックと確認の限界

- 取得対象はkon-jpの既存グループ、所属、既存チケット、Team一覧、操作スキーマ、既存Snap-in状態に限定。
- GETのみ。実行用operation.execute、設定create/update/activate、ワークフローの保存・公開、コメント投稿、メール送信は呼んでいない。
- 検索文字列によるoperations.listは類似操作も返すため、namespaceフィルターと、実際に返された操作referenceのoperations.getで照合した。先頭ページの検索結果だけで操作の存在／不存在を判断しない。
- 本調査は設定可否と現状の確認。メール送信ログ・配送ステータス・実到達の確認ではない。今後のメール受信確認はユーザーが行う。

## 参照資料

- [Routing](https://support.devrev.ai/en-US/devrev/article/wDr8m54F-routing)：担当グループ／個人への通知対象。
- [Updates](https://support.devrev.ai/en-US/devrev/article/ART-21852?job=5091960004&jobsPage=2)：購読、重要度、個人設定、未読メールの遅延。
- [Email integration](https://support.devrev.ai/en-US/devrev/article/3mePrOJO-email-integration)：担当者の通知種別ごとの個人設定。
- [Workflow action library](https://support.devrev.ai/en-US/devrev/article/I5gcoCnY-workflow-action-library)：SendNotificationはユーザー／グループ宛。
- [Send customized emails with SendGrid](https://support.devrev.ai/en-US/devrev/article/oiSCboZz-send-customized-emails-with-sendgrid)：接続、宛先、直接送信、配送確認。
- [Send Customized Emails Marketplace](https://devrev.ai/marketplace/send-emails)：有効化後にWorkflow Builderで使える送信操作。
- APIスキーマ補足：devrev/gateway、49c03d42a211ba4f460f2243736380d7b05dee64、apiv2/groups.proto・apiv2/teams/teams.proto・apiv2/workflows.proto。
- 送信操作の補足：devrev/devrev-snap-ins、8b651a3d8132ee30885c162be4b7da0bbc4904f6、send-emails/manifest.yaml・email-with-tickets/manifest.yaml。内部ソースの転載なし。現行ソースとインストール済み版の完全一致は断定しない。
