# Gmail送信操作のワークフロー対応・認証・宛先確認

初回確認日：2026-12-21。対象：kon-jp。各節はその時点の操作・結果を記録する。12/22に許可を受けてドラフトを作成・保存・構成検証。その後のテスト開始要求は500となったが、追加の切り分け許可後、APIトリガーへ変更してドラフトから確認メール1通の送信処理に成功した。有効化・公開は未実施、受信はユーザー確認待ち。メールボックスや接続の秘密値を読み取る操作は行っていない。

## 最新結果：500の切り分けと確認メール1通の送信（2026-12-22）

- SendEmailを切り離した手動トリガーのみでも、非空payloadでテスト開始APIが500。reference_id=atf1KSbOjxJho2ZhxgwDBg。実行履歴なし。空payloadだけが原因とはいえない。
- ドラフトの手動トリガー84.1.1をAPIトリガー84.1.3（devrev.api_trigger、reference_key=api_reference_check）に置き換え、送信ステップ未接続でテスト。HTTP200、トリガーのみcompleted、SendEmail未実行。run=z1lAaKc3Ewwdq6wvt3V-5yotA。
- この環境では手動トリガーとドラフトテスト開始の組み合わせで失敗し、APIトリガーでは成功することを実測。現行ソースにもAPIトリガー専用のテスト分岐があるが、内部サーバーログ未取得のため500の内部例外までは断定しない。
- 過去のSendEmail実行0件を確認して接続線を戻し、構成検証valid=true。その後、送信を伴うテスト開始は1回だけ実行した。
- 送信テストrun=z1lAaKc3Q_XcmORfaJN26JKEA。2026-12-22 17:27:42–17:27:45 JST、is_test_run=true、completed。SendEmail84.1.2もcompleted。
- workflow-step-runs.metadataの入力でTo=konchangakita+teamnotify@gmail.com、件名=[Brand Test][GMAIL-WF84-CHECK-20261222] Gmail接続確認メールを照合。
- 同APIの出力：messageId=1a29cdd189c6678f、threadId=1a29cdd189c6678f、labelIds=[UNREAD,SENT,INBOX]。Gmail送信処理の成功証拠であり、ユーザーによる受信確認とは区別する。メールボックス検索は実施していない。
- 最終照合：通常実行0件、テスト実行2件（トリガーのみ1件、送信あり1件）、全履歴のSendEmailステップ実行合計1件。WF本体／84.1はdraft。Gmail接続object_version=2・modified_date不変、WF-83はactive／object_version=5のまま。

この試験はGmail接続の送信確認であり、チケット作成／コメントの検知やチーム通知の完成を意味しない。Gmail接続はGmail操作を使う方式での要件であり、DevRevからの全メール送信に必須とはしない。以下の500停止・未実行の記述は、それぞれ当時の履歴。

## 確認メール1通のテスト開始要求：500で停止（2026-12-22）

ユーザーが「WF-84を有効化せずテスト実行し、konchangakita+teamnotify@gmail.comへ1通だけ送信」を許可。実行前に通常・テスト実行履歴がどちらも0件で、WF本体がdraftであることを確認した。

- ドラフトの送信入力だけを専用件名・合成本文へ更新し、読み戻し一致。接続参照は変更していない。
- To：konchangakita+teamnotify@gmail.com。
- Subject：[Brand Test][GMAIL-WF84-CHECK-20261222] Gmail接続確認メール。
- Body：Gmail接続・ドラフト送信確認用の合成メール。照合ID GMAIL-WF84-CHECK-20261222を含む。顧客データ・チケット本文は含めていない。
- 2026-12-22 17:18:59 JST（08:18:59 UTC）に、workflows.trigger.testを**1回だけ**呼び出した。id=workflow/84、step_reference_key=manual_reference_check、payload={}。
- 応答：HTTP 500、Internal Server Error。reference_id=BBcHWuNgafgaee86BkYRnw。workflow_run_idは返らなかった。
- 直後と再確認の2回、workflow-runs.listをis_test_run=false／trueで照合し、どちらも0件、次ページなし。SendEmailの実行結果・Gmail messageIdは取得できていない。
- WF本体と84.1はdraft、Gmail接続はobject_version=2のまま。公開・有効化・共有変更なし。

重複送信を避けるため、テスト開始要求・operation.execute・通常トリガー・再実行による代替送信は行っていない。**メール1通の送信成功は未確認で、受信確認待ちの成功扱いにはしない。** 実行履歴がないことは確認したが、内部送信ログによる未送信確定とは表現しない。

現行gatewayソースでは空payloadを拒否する分岐があるが、その場合は400を想定する実装。今回の500の発生箇所や配置済み実装との差は未確定。内部サーバーログを取得していないため、原因を空payloadと断定せず、payloadを変えて再送することもしなかった。エラー参照IDを使った切り分けと、再試行前の実行・送信状態照合が必要。

## 未実行ドラフトへの参照保存・構成検証（2026-12-22）

ユーザーから未実行ドラフトの作成許可を受け、管理APIでWF-84を新規作成した。既存フローの複製・変更ではない。

| 対象 | 保存内容・結果 |
| --- | --- |
| ワークフロー | WF-84：Gmail Connection Reference Check - DRAFT ONLY - 20261222 |
| バージョン | 84.1、status=draft。WF本体もdraft |
| 手動トリガー | workflow/84:workflow_step/84.1.1、devrev.manual_trigger。未実行 |
| 送信ステップ | workflow/84:workflow_step/84.1.2、airdrop-gmail-mcp-snap-in.send_email |
| 接続 | auth_token → keyring/0bdd52bd-9fd3-41a8-a5ea-50e90cccdf5f |
| To | konchangakita+teamnotify@gmail.com |
| 件名 | [DRAFT ONLY][GMAIL-REFERENCE-20261222] 接続参照確認・送信禁止 |
| 本文 | 接続参照・保存だけを検証する合成本文。実行禁止を明記 |
| From等 | from、cc、bcc、replyTo、threadId、添付は未設定 |
| 構成検証 | workflows.components.validate：valid=true |

作成・検証の手順：

1. 接続の事前値（object_version=2、modified_date、scope=user、共有先devu/1）と、SendEmailの必須接続型をGETで照合。
2. workflows.create後、GETでdraftを確認。
3. 手動トリガーとSendEmailをworkflow-steps.createで保存し、接続をauth_tokenに指定。step作成時にも接続型・参照検証を通過したと整合する。
4. workflow-steps.getで保存された接続ID・宛先・件名・本文を読み戻して一致を確認。validation_errorsなし。
5. workflows.components.validateへcomponents=[{type:workflow, workflow_version_id:84.1のDON}]を渡し、valid=trueを確認。eval_trigger_step_id等のイベント取得オプションは指定していない。
6. workflow-steps.listは保存版の2件、次ページなし。workflow-runs.listをis_test_run=false／trueで別々に取得し、通常・テストとも0件、次ページなしを確認。
7. WF本体と84.1がdraftのまま、Gmail接続のobject_version=2・modified_date=2026-12-22T08:12:32.891Z・scope=user・共有先devu/1のままであることをassert。既存WF-83もactive／object_version=5のまま。

結論：**共有済みGmail接続を指定したSendEmailを、管理主体devu/1で未実行ドラフトへ参照・保存でき、構成検証も成功した。** スキーマの型一致だけだった前段より確認が進んだ。接続所有者による再ログインや、組織全体への公開は必要なかった。

ただし構成検証の成功は、無人実行時のOAuthトークン利用・Gmail送信API成功・メール到達の証明ではない。通常・テスト実行は0件。有効化・公開・operation.execute・workflows.trigger・workflows.trigger.test・再実行APIは呼んでいない。新規ドラフトのサービス主体が自動作成される点はWF作成に伴うものとして、既存接続の共有変更とは区別する。

本ドラフトは接続参照の確認用であり、新規チケット／顧客追加返信トリガーや重複抑止を組み込んだ本番通知フローではない。今後も実行許可なしに手動トリガーを起動しない。

## ユーザーによる共有後の再確認（2026-12-22）

ユーザーから共有完了の報告後、同じ管理主体devu/1で読み取り再確認した。

- 対象接続の通常keyrings.getが403から200へ変化。通常のkeyrings.listにも表示され、次ページなし。
- shared_withにdevu/1（satoru.kondou@devrev.ai）、役割Viewerが追加されている。所有者はdevu/3のまま、scope=userのまま。組織全体へ公開した、orgスコープへ変更したとは扱わない。
- object_version=2、modified_date=2026-12-22T08:12:32.891Z。status=active、gmail.send権限あり。
- SendEmailのis_workflow_node=true、必須auth_tokenの接続型と一致することを再照合。

これにより今回の管理主体から接続を通常参照できることは確認できた。Viewerによるメタデータ参照成功を、実行時のトークン取得や自動WFによる送信成功と同一視しない。次は未実行のドラフトWFで接続参照を保存・検証する段階。今回はGETのみで、こちらによる共有変更・WF作成・送信はしていない。

## ワークフローからの参照条件の確認（2026-12-22、共有前）

共有設定変更・メール送信なしの指示を受け、接続型だけでなく参照権限を切り分けた。

| 確認 | 実API結果 |
| --- | --- |
| SendEmailの接続スロット | auth_token必須、対象のGmail接続型を受け付ける。is_workflow_node=true |
| 対象接続の所有者 | devu/3、konchangakita@gmail.com |
| 公開範囲 | scope=user、is_private=true、shared_withなし |
| 管理者向け一覧 | include_private=trueならメタデータを参照可能 |
| 通常のkeyrings.get | 今回の管理主体devu/1からは403 Forbidden。メタデータ一覧の閲覧と接続利用の権限を混同しない |
| 前後照合 | object_version=1、modified_date=2026-12-22T08:06:04.756Zのまま。非公開・未共有のままであることをassertで確認 |

403後に別主体のトークン発行・なり代わり・共有設定変更・接続秘密値の取得で利用を試すことはしていない。

既存WF-83のworkflows.getでは独自サービスアカウントsvcacc/172を確認した。ただしWF-83は顧客向け自動受付用であり、今回のGmail接続を紐付ける対象として変更していない。その存在は、新規メール通知WFが個人接続を利用できる証拠ではない。

現行実装の補足：ワークフローの接続検証では接続型と参照権限を検査する。個別のoperation.executeには、サービスアカウントがユーザースコープの非公開接続を使う際の実行文脈に条件がある。この個別実行の条件を、すべての自動WF実行経路に同一と断定しない。スキーマ取得APIのoperations.schemaは接続参照を指定できるが、その成功を保存・公開・無人実行時の接続認可成功の代わりにしない。今回は呼んでいない。

workflows.components.validateの入力は保存済みのWFバージョン／ステップIDで、未保存のステップJSONをそのまま渡す方式ではない。保存済みの社内通知用WFはまだ作っていない。検証のためにWFを新設したり、WF-83へGmail送信ステップを追加したり、公開／実行したりしていない。検証APIにはイベント取得用リソースを作るオプションもあるため、読み取り確認として無条件には実行しない。

結論：**接続型は適合するが、現在の管理主体からこの非公開接続を参照してWFへ組み込めることは確認できず、通常GETは拒否された。** 共有を変えずに次へ進む候補は、接続所有者本人の正規セッションで接続選択を確認し、許可された段階で実行しないドラフトWFの参照・保存検証を行うこと。その場合も自動実行主体による利用は別の確認が必要。現時点の結果を「参照可能・送信準備完了」とは報告しない。

補足ソース：devrev/gateway、37d702ed9ae7773b7d81e76d8bf78e88ddbe05bfのapiv2/workflows.proto・workflows.go、およびdevrev/flow、93f9cb95821d50289b068cc57cd8060a1a7ec3c5の接続検証・個別操作実行の定義とテスト。kon-jpの配置済みコードとの完全一致や実行ログは未確認。内部コード転載なし。

## ユーザーによるGmail接続作成後の再確認（2026-12-22）

ユーザーの作成完了報告後、管理者用include_private=trueを指定したkeyrings.listで、新しい接続「Konchangakita Gmail 2026/12/22 17:06」を確認した。

- ID：keyring/0bdd52bd-9fd3-41a8-a5ea-50e90cccdf5f、作成日時2026-12-22T08:06:04.756Z。
- type_id=airdrop-gmail-mcp-snap-in.gmail_oauth_connection。ライブSendEmailの要求する接続型と一致。
- status=active、oauth_scopesにgmail.sendを含む。openid、userinfo.email、gmail.readonly、gmail.compose、gmail.modifyも記録されている。
- scope=user、is_private=true。通常一覧では非表示だったため、従来の「見える範囲で0件」を不存在と取り違えない。非公開を含む一覧でも次ページなし。
- 既存のdevrev-google-email型接続も非公開一覧で確認できたが、今回のSendEmailが要求する接続型とは別。新しい専用接続との混同を避ける。

接続メタデータの読み取りだけで、トークン更新・認証確認のためのGmail呼び出し・操作実行・共有範囲変更・送信はしていない。activeと許可スコープは確認できたが、個人の非公開接続を無人ワークフローの実行主体から利用できるか、実送信できるかは未検証。利用のために組織全体公開へ自動変更しない。

## インストール後の再確認（2026-12-22）

ユーザーからインストール完了の報告後、読み取りAPIで再照合した。**現在はGmailがactiveで、SendEmailのワークフロー対応をkon-jpのライブ操作スキーマでも確認済み。** 以下の12/21のドラフト時点の記録は履歴として残す。

- 同じSnap-in ID、バージョン0.0.13、object_version=72、status=active。
- 対象namespaceのoperations.listは14操作、次ページなし。send_emailのreferenceが生成されている。
- operations.get：airdrop-gmail-mcp-snap-in.send_email、metadata.is_workflow_node=true。
- 宛先toは必須text、subjectも必須text。bodyはrich_textで、説明にはhtmlBody／bodyArtifactIdを使わない場合に必要とある。fromは任意で、認証したアカウントに送信権限があるアドレスを指定する定義。
- keyring_definitions：auth_tokenが必須、型airdrop-gmail-mcp-snap-in.gmail_oauth_connection、複数接続不可。
- 出力はmessageId、threadId、labelIds。操作は非冪等の定義なので、実行を読み取り確認に使わない。
- 対象型のkeyrings.listは今回の管理主体から見える範囲で0件、次ページなし。個人の非公開接続の不存在や、Google認証の完了までは断定しない。

今回こちらが行ったのはGETのみ。ユーザー自身による有効化と、こちらの読み取り確認を区別する。OAuth認証・接続作成・フロー作成・操作実行・メール送信は行っていない。次の準備は、送信に使うGoogleアカウントのOAuth接続と、ワークフローからの接続参照の確認。

## 初回調査時点の判断（2026-12-21）

**Gmail Snap-inの現行定義には、ワークフロー対応のSendEmailがある。固定の+アドレスを宛先として指定できる。ただし、現在のkon-jpではドラフトのため、そのまま稼働する状態ではない。**

従来の「既存Gmailは検索・Computer連携用で、送信対応は未確認」という説明を補足・訂正する。このGmailには送信操作自体も定義されている。SendGridを必須とする理由はなくなった。一方、現行リポジトリと保存版0.0.13の完全一致、および公開後の実行成功は未確認。

| 確認項目 | 根拠 | 結果 |
| --- | --- | --- |
| インストール状態 | snap-ins.list / snap-ins.get | Gmail、draft、保存版0.0.13 |
| インストール済み定義の送信操作 | snap-ins.getのoperations | send_emailが存在。ただしreference未生成 |
| ワークフロー対応 | 現行manifest | send_emailのmetadata.is_workflow_node=true |
| 現在利用可能なGmail操作 | namespace指定のoperations.list | 0件、次ページなし |
| 宛先 | 現行manifest・送信実装 | toは必須text。メール文字列を直接使い、ユーザーID解決処理を挟まない |
| 認証 | 現行manifest・実装、実APIの接続型参照 | Google OAuth2接続を操作のauth_tokenへ割り当てる |
| 既存の利用可能な接続 | 対象型でkeyrings.list | 今回の管理主体から見える範囲では0件、次ページなし |
| 調査中の変更 | snap-ins.getの前後照合 | draft、object_version=67、modified_dateが同一 |

## 実APIで確認した対象

- GmailのSnap-in ID：snap_in/15503f94-73cf-447d-ad85-c9fcda0f2274。
- slug：airdrop-gmail-mcp-snap-in。保存バージョン：0.0.13。
- operationsにはsearch_emails、read_email、send_email、draft_email等が宣言されている。send_emailの要素はnameだけで、稼働中の操作referenceはない。
- `operations.list?namespace=airdrop-gmail-mcp-snap-in&limit=100`：operations=[]、next_cursorなし。
- keyring型の参照：airdrop-gmail-mcp-snap-in.gmail_oauth_connection。
- `keyrings.list?type_ids=airdrop-gmail-mcp-snap-in.gmail_oauth_connection`：200、keyrings=[]、cursorなし。include_privateは指定していない。他人の非公開接続まで存在しないとは断定しない。
- 調査前後ともmodified_date=2026-12-17T09:42:39.374Z、object_version=67、status=draftをassertで照合。

共有パッケージ版の取得は先の調査で外部Dev組織のDONとして403だった。今回はそれを迂回せず、インストール済みSnap-inの宣言と現行ソースを分けて評価した。利用可能なワークフロー操作が0件の現状で、operation.executeを試すことはしていない。

## 必要な認証

Google OAuth 2.0で、実際に送信するGoogleアカウントのGmail接続を用意する。操作の接続スロット名はauth_token、接続型はgmail_oauth_connection。Googleアクセストークンは接続から実行時に渡される。DevRevのPATをGmail送信の認証として使う方式ではない。

現行manifestで要求されるスコープ：

| スコープ | 用途 |
| --- | --- |
| openid | Googleアカウントの識別 |
| userinfo.email | 接続アカウントのメール識別 |
| gmail.readonly | メールの読み取り・検索 |
| gmail.send | メール送信 |
| gmail.compose | 下書き・送信 |
| gmail.modify | メール・ラベル等の操作。Google仕様ではゴミ箱を経由しない即時の完全削除までは含まない |

userinfo.emailとgmail.*はhttps://www.googleapis.com/auth/以下の値。現行Snap-inは送信だけでなく複数操作向けの権限を一括要求する定義であり、「gmail.sendだけを許可すればこのSnap-in全体をそのまま設定できる」とは説明しない。実際の保存版の同意スコープは接続準備時に確認する。今回は認証・同意画面を開いていない。

将来の設定時は、接続の利用範囲とワークフローの実行主体がその接続を参照できることを確認する。個人のComputerで使えることを、無人ワークフローでも使える証拠とは扱わない。組織全体に接続を公開することを前提条件にせず、必要な範囲を確認してから決める。

## 宛先と入力方法

現行定義・実装による初期試験の入力案：

| 入力 | 値・方針 |
| --- | --- |
| to | `konchangakita+teamnotify@gmail.com`（text、必須） |
| subject | 専用照合IDとTKT番号を含む件名（text、必須） |
| body | 合成の通知文。初期はプレーンテキスト |
| from | 初期は未指定で接続アカウントによる送信を確認する案。指定する場合はそのGoogleアカウントに送信権限があるアドレスのみ |
| cc / bcc | 初期試験では未指定 |
| htmlBody / 添付 / threadId | 初期試験では未指定 |
| replyTo | 運用確定前は未指定。通知メールへの返信でTKTが更新されるとは扱わない |

body、htmlBody、bodyArtifactIdの少なくとも1つが必要な現行定義・実装。初期試験ではbodyを使う。toには単一メール文字列を渡す。実装は複数宛先のカンマ区切りも説明するが、今回の試験は1宛先に限定する。

現行送信処理はGmail APIのusers/me/messages/sendを使用する。toはMIMEのToヘッダーへ入り、DevRevのRev／DevユーザーIDに変換されない。この送信方式では試験先+アドレスをRevユーザーとして新設する必要はない。Googleの+受信先は作成不要で、Fromとして+アドレスを使う権限とは別の話。

戻り値はmessageId、threadId、labelIds。実装上はerrorが出力される失敗経路もあるので、ワークフローの見た目の完了だけでなく出力を照合する。これらのIDやSENTラベルは最終受信箱への到達を保証する値ではない。受信確認はユーザーが行う。

## 次の設定段階へ進む条件

1. 保存版でSendEmailをWFノードとして使えることを有効化後の操作スキーマで再確認する。必要な版の変更は別途判断する。
2. 送信者とOAuth接続・要求範囲を確認する。接続が失効した場合の再認証担当も決める。
3. ワークフローの実行主体がその接続を参照できることを確認する。
4. toを試験用+アドレスに固定し、合成件名・本文、初期はFrom指定なしで接続確認1通を送る計画とする。
5. 送信出力とユーザーによる実受信を照合後、新規チケット／顧客返信のイベント試験へ進む。

上記は将来の手順。今回の許可範囲は読み取り確認のみで、有効化・版変更・OAuth・フロー作成・テスト実行・送信は行っていない。PATは管理用読み取りのみで使用し、トークンの発行や権限変更もしていない。

## 根拠

- kon-jpの実API：上記のsnap-ins.list/get、operations.list、keyrings.list。
- 実装・定義補足：devrev/airsync-gmail、75a4fbc155abeabaa585fe2d2b36cfb8af98712b、manifest.yaml、README.md、docs/SUPPORTED_OPERATIONS.md、code/src/functions/operation_handler/send_email.ts・utils.ts。内部コードの転載なし。保存版との完全一致は未確認。
- [Gmail Marketplace](https://next.growth.devrev.ai/marketplace/gmail-mcp-airsync)：検索だけでなく送信・下書きの機能も案内。WF対応フラグ自体の根拠はmanifest。
- [GoogleのGmail APIスコープ](https://developers.google.com/workspace/gmail/api/auth/scopes)：送信・変更等の権限範囲。
- [Googleのメール送信仕様](https://developers.google.com/workspace/gmail/api/guides/sending)：Gmail APIによる送信。

結果は[テスト計画](support-team-email-workflow-plan.md)に反映。設定変更・送信・コミット・プッシュなし。
