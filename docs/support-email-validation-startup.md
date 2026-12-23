# メール通知検証：開始準備

状態：準備のみ。検証未開始。接続確認の結果は末尾に記録。チケットへのサポート返信はDevRev UIから行う範囲に絞り、独自サポートサイトへのOPログインは不要とする。過去の設定値は開始前に読み直す。

最新の読み取り確認・認証の停止理由・残る変更は[実行環境の確認結果](support-email-runtime-readiness.md)に集約。以下には過去スナップショットを含む。

## 現在の検証計画

[+si起票者本人へのメール検証計画](support-reporter-email-validation-plan.md)を正とする。+si本人の起票による作成受付と、DevRev UIからの公開返信のメールを別々に確認する。test-team全員への通知・社内メール設定変更・Group割り当て・購読追加・WF-85実行は保留。Bの全体メール設定未確定は顧客宛検証の開始条件から外す。

+siの認証メールは1回送信済みでコード入力待ち。ログイン後の起票フォーム・workspace確認は未完了。Brandは比較・変更しない。設定変更・検証はまだ開始しない。以下の全員通知向け設定値・旧案は履歴として残す。

## 記録する項目

試験ID／操作時刻JST・UTC／経路／Brand・workspace／起票者・報告者・担当者／投稿者・公開範囲／通知設定・既読状態／WF・実行・ステップID／通知ID／送信応答／実受信先・受信時刻／ユーザー提供原文の必要なヘッダー。

受信箱は自動検索しない。実ヘッダーはユーザー提供原文で照合する。

参照：[引き継ぎ](support-email-notification-handoff.md)、[Send Email読み取り結果](support-send-email-readonly-check.md)、[WF計画](support-team-email-workflow-plan.md)。

## 接続準備の実確認（2026-12-23、初回スナップショット）

検証は未開始。接続確認と既存設定のGETのみを実施。

| 対象 | 結果 |
| --- | --- |
| kon-jp API | dev-orgs.self／dev-users.selfが200。ORG=devo/6M2YuzjOnn、主体devu/1（satoru-kondou）、active |
| 標準DevRevコネクター | devo/0のユーザーコンテキストが返るためkon-jp用には使用しない |
| Chrome個人プロファイル | kon-jpのワークフロー一覧を表示可能。Computer入力の入口あり。作成依頼は未送信 |
| Chrome職場プロファイル | kon-jpのアカウント画面でSatoru kon-jp／satoru.kondou@devrev.aiを確認 |
| 標準顧客ポータル | 古い認証タブの通信エラーを再読み込み後、古い戻り先が404。正規入口 /en-US/kon-jp/directories へ移動しSupport pilot EU／Account Aでログイン済み表示を確認 |
| 独自カスタマーサイト | 職場プロファイルで+eu、Account A／work1のログイン済み表示を確認。投稿操作なし |
| 独自OP画面 | 個人プロファイルで /support/operator/ を開くとログイン画面。確認時は未ログイン。方針変更によりログイン不要・今回の検証対象外 |
| Gmail送信用接続 | kon-jpの接続画面で既存「Konchangakita Gmail 2026/12/22 17:06」が有効表示。実行時の有効性は未試験。AirSyncの警告とは区別 |
| WF-83 | GETでactive、object_version=5、現在参照版83.2（published）。過去資料の条件をそのまま現行条件とみなさない |
| WF-84 | GETでdraft、object_version=1、参照版84.1。未実行・再送なし |
| WF-85 | 追加でmail-test、active、object_version=4、参照版85.2（published）を確認。既存資料にないため通知混入条件を調べる必要あり |

初回確認時点では開始条件は未充足だった。返信者・公開範囲・WF条件・イベント別通知設定は後節で確認済み。最新の残項目は全員通知計画を参照。準備完了と判定するまで検証イベントを作らない。接続準備完了を理由に自動で検証を開始しない。

## DevRev UI返信・通知・WF条件の読み取り確認（2026-12-23）

今回も準備のみ。ブラウザの既存チケット表示、設定画面・公開版WFの表示専用ノード、GET APIで確認した。本文入力・送信・設定保存・WF編集／実行は行っていない。WF一覧で一度タグ選択メニューが開いたが、選択せずEscapeで閉じた。

### 返信者と公開範囲

- 職場プロファイルのDevRev UIはSatoru kon-jp。API主体devu/1（satoru.kondou@devrev.ai）と対応する。今後このプロファイルから返信する場合の投稿者候補。メールの実From表示名と同一とは断定しない。
- 既存TKT-365で「カスタマーメッセージ」と「内部ディスカッション」が分かれていることを確認。顧客向け試験は前者、内部コメントは後者として独立に扱う。今回は閲覧タブの切替のみ。
- カスタマーメッセージ欄に「このメッセージは次の報告者に送信されます」と表示。報告者はSupport pilot EU（+eu）。UIにはAccount A - Default Workspaceの表示もあるが、同workspace全員へ届くという意味に拡張しない。
- 既存のOmnipresent AgentのSuggested Responseには「kon-jpメンバーにのみ表示されます」の表示あり。提案文のUse／Cancelは操作していない。公開コメントとAI提案を区別する。
- TKT-365はAPIでsource_channel=portal、brand=null、rev_org=Account A - Default Workspace、owned_by=devu/3、reported_by=+eu。Brand Test／work1の基準チケットではないため、UI構造の確認用としてのみ参照した。

### 通知条件

組織の実効値はpreferences.get(org_preferences)で`support.notification_preferences.disable_default_rev_emails=false`、`conv_msg_email_delay=30`。Email Integrationのinactiveな保存値「Disable Customer Notifications」を、実効的な全顧客通知OFFと扱わない。今回遅延値の単位・TKT通知への適用は確定していない。

本人のブラウザ通知設定で確認したメール列（封筒アイコン）の状態：

| 通知 | 返信者devu/1 Satoru kon-jp | 担当者devu/3 Konchangakita |
| --- | --- | --- |
| エージェントが返信 | ON／重要 | OFF／重要 |
| カスタマーメッセージ | ON／重要 | OFF／重要 |
| 誰かがコメント | ON／重要 | OFF／重要 |
| 個人割り当て | ON／重要 | ON／重要 |
| グループ割り当て | OFF／その他 | ON／重要 |
| Workflow - 85の通知者別優先度 | 重要 | 重要 |

devu/1はAPIでもenable_email_notifications=true、email_notifications=important、顧客コメント／購読コメントのemailにdisable指定なしを照合。devu/3は本人UIによる確認で、別人のPATから本人設定を取得したとは扱わない。画面には購読された対象でのみ通知を受ける旨がある。個々のチケットの購読者一覧や自己操作抑制までは未確定。

現状のdevu/3のメールOFFのままでは、顧客・サポートコメント通知の「メールON時の到達」を検証したことにはならない。必要な設定変更案は、実施前に提示する。今回は変更なし。

### WF-83 EU Portal Receipt Pilot

active、object_version=5、公開版83.2。GETで以下を照合した。

1. Ticket Createdを起点に、source_channel='portal' AND reported_by件数=1 AND 唯一の報告者がrevu/30u23epL（Support pilot EU／+eu）である条件を評価。
2. 対象チケットへAdd Comment、visibility=external。本文は「【自動受付】お問い合わせを受け付けました。受付番号：<TKT番号>。担当者が内容を確認し、順次ご連絡いたします。」。
3. この公開版のフィルターには件名・Brand・workspaceによる制限なし。

+eu単独報告者のportal起票は、Brandを変えてもWF-83を除外できない。標準作成受付試験では条件外の既存テスト報告者を選ぶか、別途合意した対応が必要。WF-83は停止・編集していない。

### WF-85 mail-test

active、object_version=8、公開版85.2、modified_date=2026-12-23T01:48:00.637Z。前回確認時のobject_version=4から変わっているため、今回の公開ステップを取り直した。

- 起点：devrev.api_trigger、reference_key=api_trigger_1。入力スキーマはtextのaaa。取得したステップにフィルター指定なし。
- 次処理：devrev.send_notification。receiversはgroup/29（test-team）。タイトル・email_subjectは「メール送信テスト」、本文は「これはテストメールです。」。content_template_idはnotification_content_template/3。Linked Objectの保存指定なし。
- group/29はDevユーザーのstatic Groupで、Teamへの関連spaceを持つ。members.listはdevu/1とdevu/3、次ページなし。Team宛を直接指定する操作ではなく、Groupを指定している。
- 表示専用ノードの説明には、既定でImportant通知を作り、未読のImportant通知はメール送信対象、受信者が通知者別優先度をOthersにするとメールを停止できる旨がある。両本人UIではWorkflow - 85は重要。
- この公開構成はチケット作成／コメント起点ではない。API起動がなければ、それらのチケット操作だけでWF-85が起動する構成ではない。ただし外部からの並行API起動の有無までは確認していない。
- 今回APIトリガーは呼び出しておらず、既存WF-85の成功・メール到達の検証も行っていない。

### 準備上の判断

返信者・公開欄・主要通知条件とWF-83／85の条件確認は完了。この時点の残項目は後続の全員通知計画で整理済み。Brandは比較せず、+siを初回報告者候補とする。既存WF-85を使う場合は現状Group2名宛である点を計画に織り込む。検証は引き続き未開始。

## 旧案の記録：WF-83除外報告者・個人担当向け手順（2026-12-23）

この節の個人担当中心の変更案・実測順は、上記test-team全員向け計画で置き換えた。候補RevのAPI確認は参考記録として残す。

準備のみ。今回の外部操作は既存RevとWF-83のGET。ログイン切替・認証メール送信・設定変更・チケット作成・返信・WF実行は行っていない。

### 既存報告者の候補

| 候補 | 今回のAPI確認 | 位置付け |
| --- | --- | --- |
| Support pilot SIer／konchangakita+si@gmail.com／revu/1BPGtGqs | active、work1所属 | 第一候補。既存資料でも独自サイトの顧客ページ用会員として登録済み |
| user111／konchangakita+111@gmail.com／revu/1EqomwJXy | active、work1所属 | 予備候補。今回の初期役割未付与という過去記録があり、権限の追加確認が必要 |
| Support pilot Operator／+op／revu/KUZP2fJ5 | active、work1所属 | WF-83条件からは外れるが、オペレーター役なので今回の顧客起票者には選ばない |

WF-83はactive、object_version=5、現在版83.2を再取得し、portal AND reported_by件数=1 AND +euの条件が不変であることを確認した。+siを**単独のreported_by**にすれば、portal経由でも最後の条件がfalseとなり対象外。+euとの複数報告者で除外する案は、通知先が変わるため採用しない。

これは条件式と既存レコードによる判断で、実イベントでの除外検証はまだしていない。created_byが+siでもreported_byが+euなら除外できないため、両方を区別して確認する。

+siはSIer役だが、最初のケースでは「+si本人が問い合わせの報告者であり、その本人へ通知する」条件に限定する。顧客本人への代理起票の配送試験や+euとの比較結果には置き換えない。

+siの標準ポータル認証・起票権限と、選択できるworkspace／Brandは未確認。既存の+euログインを無断で切り替えず、別ブラウザセッション等の使い方を決めてから認証準備する。認証メールと通知試験メールは分ける。独自サイトの会員登録済みという記録だけで、標準ポータルでも利用準備済みとは判定しない。

### 担当者メールをONにする項目（変更案、未実施）

対象：Konchangakita（devu/3、konchangakita@gmail.com）本人のDevRev UI > 設定 > 通知 > 一般。優先度は現在いずれも「重要」なので維持し、メール列（封筒）のみを変更する案。

| 項目 | 前回本人UI確認値 | 提案 | 用途 |
| --- | --- | --- | --- |
| カスタマーメッセージがある場合 | メールOFF／重要 | メールON | 顧客公開コメント→担当者 |
| 誰かがコメントしたとき | メールOFF／重要 | メールON | 別サポートのコメント→担当者 |
| エージェントが返信したとき | メールOFF／重要 | 初回は変更しない | AIエージェント返信を独立に検証する場合に追加判断。人間Devの返信をこの通知種別と決めつけない |
| 自分が割り当てられたとき | メールON／重要 | 維持 | 個人担当の割り当てメール |
| 自分のグループが割り当てられたとき | メールON／重要 | 維持 | 後続のGroupケース |
| Workflow - 85 | 通知者別優先度が重要 | 維持 | Send Notificationの独立ケース。一般のグループ割り当て設定とは別 |

実施前に本人の最新値と全体のメール有効状態を再確認し、変更前後を記録する。ブラウザ通知など他列は変更しない。個別チケットで通知を受ける購読条件も確認する。ONにしたことだけでメール到達を保証しない。

### 最初の実測手順案（まだ開始しない）

1. **準備を完了する**：+siの標準ポータルログインと起票画面の選択肢を確認する。起票せず、reported_by=+si単独、Brand／workspace、担当devu/3の予定値を確定する。Brand Test／work1を選べない場合は、設定変更や起票後の付替えで揃えず、利用可能な組み合わせを先に提示する。最初はポータル1経路だけとし、独自サイトに切り替える場合は別ケースとして計画を改める。
2. **変更・実測の許可範囲を確定してから**、上記2項目のメールを本人UIでONにし、読み戻す。WF-83／85・組織設定は変更しない。これは今の準備には含めない。
3. **作成のみ1件**：+si本人のポータルから専用照合IDを含む合成チケットを1件作成し、追加返信せず停止。標準フォームが担当を決める場合はその動作を記録し、作成後の再割り当てを同じ試験に混ぜない。APIでcreated_by／reported_by／source_channel／Brand／workspace／担当と公開コメント件数を読み戻す。WF-83由来の公開受付投稿や他の自動公開返信があれば「作成のみ」の結果に混ぜず、その時点で切り分ける。WF-85のAPIトリガーは呼ばない。
4. **初期観測窓10分**：+si宛の顧客受付メールと、通常アドレス宛の担当割り当てメールを別にユーザーが確認する。新規ID、実宛先、本文、受信時刻を記録。10分はSLAではなく、未着は観測窓内の未着として扱い、自動再送しない。
5. **DevRev UIから公開返信1件**：前段の結果を記録した後、devu/1から「カスタマーメッセージ」へ別照合IDの合成返信を1件投稿する段階へ進む。+siの報告者表示と公開欄を送信前に確認。+si宛顧客通知とdevu/3宛社内通知は別々に10分観測する。内部ディスカッションやAI提案のUseを使わない。
6. **顧客公開コメント1件**：さらに前段の記録後、+siから公開コメントを1件追加し、devu/3宛メールを10分観測する。AI・WFの自動返信が発生した場合は投稿者・時刻・本文を分離して照合する。

作成、サポート公開返信、顧客公開コメントを連続で実行せず、各段階の受信照合を終えてから進む。Send Notification／Groupケースは別枠で実施し、上記チケット試験に混ぜない。現在のWF-85は2名宛のGroup通知であるため、個人Dev最小ケースの代用にはしない。
