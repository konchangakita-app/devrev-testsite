# kon-jp メール通知設定と受付メール検証（2026-12-17〜19）

公式仕様と機能区分の一覧は[support-email-notification-specification.md](support-email-notification-specification.md)を参照。TKT-366の変換・未着・条件照合は本書末尾に記録。

## 確定した設定と結果

**標準の作成受付メールは未確認。到達を確認したのは「独自WF-83が受付文を公開自動返信し、標準の返信通知メールにつなげる方式」である。** +euの通常件名TKT-365でもこの方式の到達をユーザーが確認。受信時刻・ヘッダー原本は未取得。WFは直接メールを送信していないため、この結果を「チケット作成そのものの標準受付メール成功」には数えない。

標準返信通知の実証はTKT-360、PLuG返信通知はCONV-222／223。通常リンク通知は実送信未検証、変換のみのTKT-366は未着。下記の歴史的な「受付メール」は、WF導入後のケースでは自動返信由来を意味する。分類一覧は[仕様照合資料](support-email-notification-specification.md)を正とする。

| 項目 | 現在の設定／確認結果 |
| --- | --- |
| 組織 | kon-jp（devo/6M2YuzjOnn） |
| フロー | WF-83「EU Portal Receipt Pilot」、active |
| バージョン | 83.2 published、83.1 archived |
| 起点 | 新規ticket_created |
| 適用条件 | source_channel=portal、reported_byが1名で+eu（revu/30u23epL） |
| 件名制限 | なし |
| 処理 | add_commentで番号入り受付文をexternal投稿 |
| 実行主体 | svcacc/172「Workflow - 83」 |
| 自動返信由来のメール | +eu宛、件名「Update on TKT-…」。標準の返信通知が公開受付文を通知。作成そのものの標準受付ではない |
| 実測 | コメントは約1〜2秒後。362／364のメールは約5分後に到達。即時配送・所要時間の保証ではない |
| 担当者メール | 通常アドレス宛、件名「…が更新されました」、本文は担当者割り当て。顧客メールとの重複ではない |
| 適用しない範囲 | 他の報告者、複数報告者、チャット／管理API起点、既存チケットへの遡及 |

受付文：

> 【自動受付】お問い合わせを受け付けました。受付番号：<display_id>。担当者が内容を確認し、順次ご連絡いたします。

| チケット | 検証 | 結果 |
| --- | --- | --- |
| TKT-361 | フロー導入前の本人ポータル作成、公開コメント0件 | 提示メールは担当Dev宛の割り当て通知。顧客受付とは区別 |
| TKT-362 | 83.1の対象件名、顧客詳細を閲覧 | 公開自動返信1件。+euへ返信通知メール到達 |
| TKT-363 | 83.1の件名条件外 | 自動受付0件。担当Dev宛の割り当て通知のみ確認 |
| TKT-364 | 83.1の対象件名、顧客詳細を開かない | 公開自動返信1件。+euへ返信通知メールが20:09到達 |
| TKT-365 | 83.2、通常件名「記事の閲覧方法について」 | 公開自動返信1件。+euへの返信通知メール到達をユーザーが確認済み |

362／364で閲覧有無にかかわらず到達したため、途中で検討した「詳細閲覧が今回の未着原因」という仮説は採用しない。2通の宛先は後の本文照合で訂正済み。下記は調査経過も含むため、途中の「未確認」「検証用件名限定」などは当時の状態であり、この節と末尾の83.2の結果を現状とする。

アプリにPATを実装していない。管理APIによるフロー設定にPATを使用し、受付投稿はワークフローのサービス主体で実行する。Email Integrationの有効化、既存全体フローの再開、担当者通知の停止は行っていない。

## 初期調査（2026-12-17）の結論

Email Integration の保存値 `notifications_from_address=Disable Customer Notifications` と、組織の実効設定は一致していない。Snap-in は inactive、組織の `support.notification_preferences.disable_default_rev_emails` は false で、標準顧客通知は停止されていない。したがって今回の到達は「実効的な顧客通知停止をCXだけが回避した」という証拠ではない。

Email Integration の現行実装では、activate/update hook が選択値を組織設定へ反映し、deactivate hook は停止フラグを false に戻す。現在値はこの動作と整合する。ただし過去の hook 実行ログは取得しておらず、誰がいつ変更したかまでは断定しない。

初期の読み取り調査では設定変更、追加チケット作成、メール送信、既読変更は行っていない。その後の設定・試験は各節に記録する。

## 実APIの読み取り結果

- `GET /internal/snap-ins.list`：Email Integration inactive、notifications_from_address=Disable Customer Notifications、is_email_default_channel=false、enable_bot_replies_emails=false。
- 同API：Convergence active、ticket_conv_link=true、notify_ticket_status_change_to_revuser=true、notify_part_owner_on_ticket_link=true。
- `GET /internal/preferences.get`（object=kon-jp組織DON、type=org_preferences）：disable_default_rev_emails=false、conv_msg_email_delay=30。
- 同API（object=devu/1、type=user_preferences）：enable_email_notifications=true、notification_preferences.email_notifications=important。
- 同API（object=devu/1、type=notification_preferences）：下表の設定。channels.email に disable=true の指定なし。個人設定以外の利用者へ一般化しない。

| 種類 | devu/1の優先度 | email |
| --- | --- | --- |
| object_assignment（個人割り当て） | high | 有効 |
| object_assignment_group（グループ割り当て） | medium | disable=true |
| external_comment（顧客メッセージ） | high | 有効 |
| user_participation_comment（購読コメント） | high | 有効 |
| user_participation_event（属性更新） | medium | disable=true |
| user_mentioned（本人メンション） | high | 有効 |
| user_mentioned_group（グループメンション） | high | 有効 |

subscriber.user は creator=mentions/comments、owner=mentions/comments/events、commenter=mentions/comments、mentioned=mentions。これはレコードの作成者・所有者になった後の購読条件であり、「作成した瞬間に受付メールを送る」設定ではない。

`GET /internal/notifications.list` を CONV-222・TKT-354/355/356 に絞って担当Dev本人として実行：200、total=0。自分で作成・割り当てしたテストであり、担当者通知が必ず生成されることは実証できなかった。自己操作の抑制が原因とは断定しない。

EU本人の通知レコード照会は、既存AATからのRevセッション発行が502となり未完了。認証方式を変更して回避していない。メール到達の証拠はユーザー提供本文による。

## 宛先とイベント条件

| 対象 | 通知条件・判定 |
| --- | --- |
| 顧客／reported_by | 公開返信、会話の未読返信、Convergenceによるリンク・ステージ通知など。標準フォームでチケットを作っただけの受付メールは、今回のAPI設定・公式仕様だけでは保証できない。必要ならticket_createdを起点とする受付処理を別途設計する。 |
| created_byのDev | 作成者として後続コメント等を購読する。作成者になっただけで自分宛て受付メールが必ず送られるものではない。 |
| owned_byのDev | 個人割り当て通知が有効で、通知優先度・メールチャネル・未読条件などを満たす場合。今回devu/1はimportantメール有効、個人割り当てhigh。到達は未確認。 |
| 担当グループのメンバー | グループ割り当て通知と、各メンバーの通知設定を確認する。今回devu/1のグループ割り当てメールは無効。グループメンションのメールとは別設定。 |
| REV_Operators等のRevグループ | 記事閲覧権限用グループ。Dev担当グループやメール配信リストとして自動通知されるとは扱わない。 |

公式Updates仕様では、重要通知のメールは未読の場合に5分後送信。既読・優先度・購読・Bot別設定などの影響があり、メールチャネル有効だけで到達保証にはならない。会話購読にはSupportグループの条件も記載されている。

## 今回の到達証拠

- ユーザーが +eu の受信箱で確認。
- 件名 `[kon-jp] Update on CONV-222`、送信元 `computer@notifications.devrev.ai`。
- 本文は10:09のEU発言とBrand Test CXエージェントの公開返信、受信時刻10:15 JST。
- これはチャット返信通知。チケット化通知・フォーム作成通知の到達証拠ではない。
- 約6分の到達は公式Updatesの5分遅延と時間的に整合するが、組織APIの会話遅延値30分との適用関係は未確定。送信ジョブ／配送ログを取得しておらず、CX専用タイマーの存在や停止フラグを無視する挙動は断定しない。
- TKT-355は実PLuG会話CONV-222からDevが手動変換。source_channel=plug、reported_by=EU、created_by=devu/1、owned_by=devu/1。
- TKT-356はDevRev標準の社内作成フォームから代理作成。source_channel=app、reported_by=EU、created_by=devu/1、owned_by=devu/1。独自サイトのEU作成フォーム経路の実証ではない。
- TKT-354はワークスペース変更で解除されたreported_byを作成後に補正した予備分。作成時の顧客通知の比較対象から除外。
- TKT-355/356の担当グループはUI操作後も保存を確認できていない。グループ宛て通知の実証には使用できない。

## 参照

- [Customer email notifications](https://support.devrev.ai/en-US/devrev/article/bdTvezeR-customer-email-notifications)
- [Email integration](https://support.devrev.ai/en-US/devrev/article/ART-21843)
- [Updates](https://support.devrev.ai/en-US/devrev/article/ART-21852)
- 実装確認：devrev/devrev-snap-ins の email-with-tickets/code/src/functions/hooks_handler/index.ts（125536ed8d5ff4300d3aaf80e93227f1bf81f28d）。停止フラグの設定・無効化時の復帰処理を確認。内部ソースの転載なし。
- API契約確認：devrev/gateway の apiv2/preferences.proto、preferences_composite.proto、notifications.proto（dc175157d9022532fd573001bd158a1df3947cd3）。

## 作成者と通知先を分離した実API検証（2026-12-17 10:57 JST）

ユーザーの指示により、既存の通知設定・グループメンバーを変更せず2件を作成した。PATは管理検証スクリプト内のみで使用し、サイトの認証・返信機能には組み込んでいない。

| ケース | チケット | 作成日時 JST | created_by | owned_by | group | メール確認先 |
| --- | --- | --- | --- | --- | --- | --- |
| 個人割り当て | TKT-357 / MAIL ASSIGN PERSONAL | 10:57:04 | devu/1（Satoru） | devu/3（Konchangakita） | 指定なし | konchangakita@gmail.com |
| グループ割り当て | TKT-358 / MAIL ASSIGN GROUP | 10:57:23 | devu/1（Satoru） | svcacc/3（Unassigned） | group/10（AccountA-1） | 同上（所属者はdevu/3のみ） |

- groups.members.listでAccountA-1の所属者がdevu/3だけであることを事前確認。既存Supportグループには他の利用者も所属していたため使用しなかった。
- works.createで作成し、works.getで作成者・所有者・担当グループを読み戻した。作成者と個人担当が別ユーザーであること、グループ分は個人担当がUnassignedであることをassertで確認した。
- 個人分はBrand Test。グループ分はBrand Testを指定すると「spaceのlinked groupまたは子孫グループである必要がある」と400になり未作成。設定を変更せず、ブランド指定を除いたグループ検証分を作成した。ブランド境界の条件が異なるため、同ブランド内での比較実験とは扱わない。
- 顧客報告者や公開コメントは指定せず、担当者・グループ通知の検証に絞った。
- 現在のPATはdevu/1。devu/3のpreferences.getは403。別利用者の短命セッション発行も400（no svc acc found in the auth context）で取得できず、本人の通知レコードの確認は未完了。新たな認証資格情報や権限を作って回避していない。
- 前節のdevu/1の個人設定をdevu/3に適用して推定しない。devu/3での通知生成／メール配信済み／到達の成功は未判定。ユーザーの受信箱でTKT-357とTKT-358を分けて確認する。
- recipient本人として通知を開いていない。既読によるメール抑制をこの検証操作から発生させていない。

## 作成後の再割り当て検証（2026-12-17 16:13 JST）

初回作成時のTKT-357/358関連メールについて、ユーザーから「見当たらない」と報告あり。ユーザーの追加指示に基づき、既存2件だけに以下のworks.updateを実行した。

| チケット | 変更 | 再設定時刻 JST |
| --- | --- | --- |
| TKT-357 | owned_by: Konchangakita → Unassigned → Konchangakita | 16:13:33 |
| TKT-358 | group: AccountA-1 → null → AccountA-1 | 16:13:34 |

各段階でworks.getにより旧値からの変更と最終状態を確認。created_by、modified_byはdevu/1、個人の通知先はdevu/3のまま。TKT-358の個人所有者はUnassignedのまま。通知設定・グループ所属・顧客公開コメントは変更していない。

timeline-entries.listでowned_byとgroupそれぞれの解除・再設定についてtimeline_change_event（計4件）を確認した。再設定イベントはTKT-357のchange_event/rsds4e335a7okとTKT-358のchange_event/nxts3kcdmsays。これは属性変更イベントの成立であり、受信者向け通知生成やメール配信の成功を直接証明しない。

作成者本人のnotifications.listは両チケットとも200/total=0。通知先devu/3本人の一覧は前述の認証制約により取得できず、生成済み・送信済みとは断定しない。メール確認先はkonchangakita@gmail.com。受信者側の通知を開く操作はしていない。

## 受信者本人の画面確認（2026-12-17 16:54頃 JST）

ユーザーが別のChromeプロファイル（kondou / konchangakita）にログイン後、ネイティブUIで本人のアカウントメニューにkonchangakita@gmail.comと表示されることを確認。拡張接続の職場プロファイルは引き続きSatoruであり、両者を混同しない。

- 本人のUpdates「重要・未読」にTKT-357の割り当て通知が表示された。Satoruからの作成時（約5時間前）と再割り当て時（約40分前）の2件が同じレコード内に表示。したがって個人担当の割り当て通知生成は成功していた。通知項目自体はクリックせず、既読変更していない。
- 本人のsettings/user-preferencesを開き、メールの封筒アイコン列を画面で特定。
- 「自分が割り当てられたとき」：優先度「重要」、メールOFF、もう一方のチャネルON。
- 「自分のグループが割り当てられたとき」：優先度「その他」、メールOFF、もう一方のチャネルOFF。
- 画面に表示された他の一般通知項目もメール列はOFFだった。
- TKT-357/358のメール未着には、受信者本人のメールチャネルOFFという明確な設定条件が見つかった。個人割り当ては通知生成失敗とメール未着を区別できた。TKT-358のグループ通知レコードの生成有無は未確認のまま。
- 設定変更や追加割り当て・追加送信はしていない。次の到達試験には本人の個人割り当て／グループ割り当てメールを有効化し、新しい割り当てイベントで再試験する。過去通知の再送は保証しない。

## メール通知有効化後の再試験（2026-12-17 17:02 JST）

ユーザーの明示指示により、Konchangakita本人のChromeプロファイルの通知設定を変更した。

- 個人割り当て：メールOFF→ON、優先度は重要を維持。
- グループ割り当て：メールOFF→ON、優先度はその他→重要。
- リロード後、両方ともメールON・重要で保存されていることを本人の画面で確認。その他の通知項目のメール設定やグループ所属は変更していない。
- その後、Satoruの管理APIからTKT-357をKonchangakita→Unassigned→Konchangakita、TKT-358をAccountA-1→なし→AccountA-1に再設定。
- 再設定時刻：TKT-357は17:02:54.140 JST、TKT-358は17:02:54.715 JST。
- 各段階をworks.getで確認し、作成者・変更者はdevu/1、通知先は個人devu/3／group10で、両者が異なることを再確認。TKT-358の個人担当はUnassignedを維持。
- 今回の4変更に対応するtimeline_change_eventもAPIで確認。メールの送信済み・到達済みとは扱わない。メール確認先はkonchangakita@gmail.com。受信者の通知項目を開いて既読にする操作は実施していない。

## 中断後の受信者通知一覧確認

作業再開後、Konchangakita本人のChromeプロファイルでkon-jp Updatesの「重要・未読」一覧が正常表示された。通知詳細は開かず、一覧上で以下を確認した。

- TKT-357：Satoruから本人への割り当て通知が3件まとめて表示。初回作成・メールOFF時の再割り当て・メールON後の再割り当てという既知の3回と件数が整合する。
- TKT-358：SatoruからAccountA-1グループへの割り当て通知が1件表示。メール有効化・重要化後の再割り当てに対応する表示と整合する。
- 日付表示は「昨日／1d前」で、一覧から17:02:54という秒単位の時刻までは取得していない。既知イベントとの整合と、両チケットの受信者向け通知が存在することを確認した結果である。
- 本人向けアプリ内通知の生成は両方確認済みに更新。メール送信済み／メール到達の証明とは区別する。
- 追加の割り当て変更、設定変更、通知クリック、既読変更、メール確認は行っていない。

## 割り当て通知メールの送信・配送ログAPI調査

対象2件への追加送信や再割り当てを行わず、API契約・現行実装・実データを照合した。

### 実データ

`GET /internal/timeline-entries.list?object=<ticket DON>&limit=100` は両チケットとも200。各6件のtimeline_change_event、次ページなし。メールプレビューwidget、message_id、sent_timestamp、delivery_status相当の情報は見つからなかった。これは「送信されていない」の証拠ではなく、このデータに配送記録がないという結果。

### 取得可能な情報の違い

- gateway notifications APIの契約はlist/group/count/channels/channel-content/send/mark。調査した契約には、メール送信履歴・SES Message-ID・Delivered/Bounce履歴を取得するエンドポイントを確認できなかった。
- notifications.channel-contentはメール用の件名・本文・宛先の生成／取得用であり、実送信・配送の証拠にならないため送信成否確認の代用にしない。
- SnapWidgetのemail_previewには、宛先別delivery_status、delivery_status_timestamp、理由・バウンス種別・コード、message_id、sent_timestampが定義されている。Email IntegrationではSESイベントを受けてこの情報を更新する処理がある。顧客へのメール返信の配送追跡用の仕組みであり、今回の個人／グループ割り当て通知に同じwidgetが作られることは確認できず、実データにも存在しなかった。
- notificationsサービスには、生成通知からメール送信タスクをスケジュールする処理がある。Feature Flag、Dev利用者のenable_email_notifications、high優先度などを評価し、通知ID・受信者IDで送信処理へ渡す。スケジュール済みログは実送信成功とは別。
- 調査したソースに内部送信RPCは存在するが、送信を起こす操作であり、既存配送結果を調べるAPIとしては使用しない。再送用処理も実行しない。
- 運用ログ／AWS SESへの接続・検索権限は本セッションで確認できていない。通常のkon-jp管理APIで送信成否やメールサーバー受領を確定できたとは報告しない。

### DevRev側に照合を依頼する場合の情報

- 組織：kon-jp（devo/6M2YuzjOnn）、リージョンdvrv-jp-1。
- 受信者：konchangakita@gmail.com、devu/3。
- 対象：ticket/357（個人割り当て）、ticket/358（group/10 AccountA-1への割り当て）。
- 操作ユーザー：devu/1。メールON・重要の保存確認後の再割り当て。
- 起点：2026-12-17 08:02:54 UTC（17:02:54 JST）。検索の初期範囲は08:02〜08:30 UTCとし、見つからなければ遅延・再試行を考慮して広げる。
- 本人の重要・未読一覧に両チケットの割り当て通知が存在することは確認済み。通知DONは未取得。
- 確認項目：通知に対応する送信タスクの作成／実行、送信除外理由、メール基盤への送信結果とMessage-ID、Delivery/Bounce/Reject/Delay/Suppressionの記録。依頼メッセージは外部へ送信していない。

参照した契約・実装：gatewayのapiv2/notifications.proto、apiv2/snap_widget.proto（41a44250c192d8073a02a373031d1c4a00a788e2）、devrev-snap-insのemail-with-tickets/code/src/functions/email_delivery_events/index.ts（c567f37eb747a59641ebcd66fae74a2935642810）、notificationsのinternal/infra/cdc/notifications_event_consumer.go（cdf7a0e3dec61a9dd805710afe58fa34035db9d9）。内部ソースの転載なし。

## 顧客本人への受付メール／公開返信メールの分離検証（2026-12-18）

担当Dev／グループ向け通知の調査は一旦保留。ユーザー報告ではTKT-357/358関連メールは未着。今回から顧客+euへの通知を優先する。

| 用途 | チケット | イベント時刻 JST | 識別子 |
| --- | --- | --- | --- |
| 受付のみ | TKT-359 | 作成12/18 17:28:42 | EU RECEIPT CHECK |
| 公開返信 | TKT-360 | 作成12/18 17:28:43、返信17:30:06 | EU REPLY CHECK / EU PUBLIC REPLY CHECK |

両方とも管理APIのworks.createで代理作成。reported_byはkonchangakita+eu@gmail.com（revu/30u23epL）、workspace=work1、account=Account A、brand=Brand Test、visibility=external。created_byはDev管理者であり、EUがポータル画面から自ら送信した経路とは区別する。source_channelはAPI応答で空文字。受付メールが自動生成されるか自体が検証対象であり、作成API成功をメール受付通知成功とは扱わない。

公開返信ケースだけOP（revu/KUZP2fJ5）を当該合成チケットのEditorとして共有。投稿はOP本人の短命Revセッションでinternal/timeline-entries.createを使用し、Dev PATによる返信はしていない。

返信本文：

> 【EU PUBLIC REPLY CHECK】顧客本人への公開返信メールの検証です。お問い合わせを受け付けました。この返信のチケット番号はTKT-360です。

返信IDはticket/360:comment/bsmvckwur6was、external_ref=customer-mail-20261218-op-public-reply、visibility=external。重複防止付きで1件だけ投稿。

EU本人の短命Revセッションからworks.getとtimeline-entries.listを実行し、以下をassertで確認した。

- 両チケットのreported_byがEUであること、本人から取得できること。
- TKT-359の顧客公開コメントは0件。
- TKT-360の顧客公開コメントは1件。作成者がOP本人、本文・外部参照・公開範囲が一致すること。

本番AATはVercel env runで空値となったため使用できず、管理APIから5分の検証用AATを発行して本人Revセッションを得た。act_as指定にもかかわらず既存svcacc/162とは別のサービス主体が返ることを確認し、実際の主体・有効期限を検証した上でRev本人の認証を利用。検証用AAT2件はtoken_hintで特定し、管理APIでいずれも失効200を確認した。トークン値は保存・表示していない。本番環境変数の変更なし。

メール確認先はkonchangakita+eu@gmail.com（ユーザーのGmail受信箱）。TKT-360でも作成由来のメールがあれば返信識別子の有無で区別する。メール到達・送信済み・配送済みは未確認。通知設定の変更・明示的なメール送信API呼び出しは行っていない。

## TKT-360の受信確認と、作成時受付メールの方式調査

ユーザーから、TKT-360のメールが+euに到達したとの報告あり。またsatoru.kondou@devrev.aiにも「[kon-jp] TKT - 【顧客メール検証・公開返信】EU REPLY CHECKが更新されました。」が到達した。前節の「未確認」はこのユーザー報告で更新する。Satoruは作成者・担当者を兼ねるため、どちらの条件による通知かは未分離。TKT-359の作成受付メールの受信確認は得ていない。

### 推奨する検証方式

新規チケット作成イベント → 固定文の顧客公開コメント → 顧客向け返信通知、を第一候補とする。TKT-360で実証されたのはOP Rev本人による公開返信の到達であり、自動処理のサービス主体による返信まで同じ条件で届くとは断定しない。

管理APIの読み取りで、kon-jpに次の既存構成を確認した。

- WF-48「After-Hours Auto-Reply」はpaused。今回変更・有効化していない。
- 起点：`devrev.ticket_created`。
- 返信操作：`devrev.add_comment`。
- 入力object：`$get('ticket_created_1', 'output').id`。
- 入力visibility：`external`。
- 入力body：営業時間外の日本語固定受付文。
- この構成の存在は設定可能性の証拠であり、メール配送成功の証拠ではない。既存フローは全チケット対象のため、そのまま再開しない。

初回パイロットは独立フローとし、Brand Test（brand/1）、reporter=+eu（revu/30u23epL）、専用external_ref接頭辞をすべて満たす合成チケットだけを対象にする。既存のTKT-359は作成済みなので、新規作成イベントの検証には別の合成チケットを1件使う。条件外の合成チケットも1件で除外を確認する。

受付文案：

> お問い合わせを受け付けました。担当者が内容を確認し、順次ご連絡いたします。

チケット番号の差し込みはイベント出力のdisplay_idを確認してから追加する。再実行時の重複投稿を避けるため、チケットIDに紐づく受付済み記録と既存受付コメント照合を設計する。同時実行時の排他・再試行も別途確認し、「作成イベントなので必ず1回」とは扱わない。

セルフチェック項目：トリガー条件の一致／不一致、実行ログの各ステップ結果、公開コメントの件数・本文・実際の投稿主体、reported_byが+euのままであること、EU本人からの閲覧。メール到達はユーザーが確認する。公開コメント作成成功を送信成功と混同しない。

### 他方式との違いと注意点

- Email IntegrationのAuto-replyは新しい受信メールが起点。画面/APIから作成した全チケットの受付通知を保証する設定ではない。
- 同Integrationの「Allow automations to send emails」はworkflow/botメールの許可設定。実装のfilter.tsでも、service account/sys userのコメントはenable_bot_replies_emails=false時に除外されることを確認。ただしこれはEmail Integration経路の処理であり、現在inactiveの同Integrationに対する値を変更しただけで、標準通知経路を含めて解決するとはいえない。
- 既存Integrationの一括有効化や、組織全体の送信条件変更は実施していない。まず独立フローの狭い条件で、自動処理の公開返信が現在の標準通知経路から届くかを試験する。届かなければ自動処理主体の除外条件を切り分け、専用メール送信接続を使う方式と比較する。
- 外部メールプロバイダーによる直接送信は、送信元接続・宛先抽出・二重送信防止・返信のチケット紐付けを別途設計する必要があるため、最初の候補にはしない。

参照：

- [Workflow triggers](https://support.devrev.ai/en-US/devrev/article/VkS59UzH-workflow-triggers)
- [Email integration settings](https://support.devrev.ai/en-US/devrev/article/FuB1xNSr-email-integration-settings)（Auto-reply、Allow automations to send emails）
- 内部実装照合：devrev-snap-ins、email-with-tickets/code/src/functions/devrev_webhook_handler/filter.ts、c567f37eb747a59641ebcd66fae74a2935642810。内部ソース転載なし。

今回の方式調査では既存ワークフローの読み取りと資料更新のみ。新規チケット・コメント・ワークフローの作成、メール送信、設定有効化、アプリ変更、コミット、デプロイはしていない。自動処理主体でのメール到達試験は未実施。

## 実画面による受付経路比較：進行中（2026-12-18）

ユーザーの依頼により、管理APIの代理作成ではなく、+eu本人の画面操作で比較を開始。

- 標準ポータル https://support.devrev.ai/en-US/kon-jp/directories はSatoruでログインしていたためログアウトし、+euのメール認証を開始。コード送信済み表示を確認。コードはユーザーへ照会中で、ポータル起点のチケットはまだ作成していない。認証メールを受付メールと混同しない。
- デモサイトには+euで通常ログイン。customerページのBrand Test PLuGで「チャットを開始」から初回メッセージを1件送信した。識別子はEU CHAT RECEIPT 20261218。画面表示は17:52 JST。
- 管理側でCONV-223、メンバーSupport pilot EU、workspace=work1、Brand Testであることを確認。CXエージェントの公開自動返信が発生し、「この窓口ではチケット作成できない」と回答。別途Omnipresent Agentの内部Suggested Responseも表示されたが、Useは押していない。
- こちらから顧客／担当者の追加返信は投稿していない。ただしCX自動返信が既に発生しているため、厳密な「公開返信ゼロ」のチャット比較にはなっていない。届いた場合はCONV-223のチャット返信メールとチケット受付通知を区別する。
- 管理画面の「チケットに変換する」を開いた。確認画面に会話がアーカイブされ、元に戻せないと明記されているため、最終「進む」は押さず操作時確認を照会中。チケット化完了とは報告しない。
- 設定・CXエージェント・通知フロー・アプリコードの変更なし。メール受信箱は確認していない。

### ポータル本人作成の完了：TKT-361

ユーザーが別Chromeプロファイル（kondou / konchangakita）で+euにログインした後、そのネイティブUIで標準ポータルの「＋チケット」から作成した。認証コードの再送・取得は不要となった。

- 件名：【受付経路比較・ポータル】EU PORTAL RECEIPT 20261218。
- 作成日時：2026-12-18 17:56:14.379 JST（08:56:14.379 UTC）。
- 画面の「チケットを受け付けました」、TKT-361詳細、ソースチャネル「ポータル」、報告者Support pilot EUを確認。
- 管理API works.getでcreated_by／reported_byがともにrevu/30u23epL（konchangakita+eu@gmail.com）、source_channel=portalをassertで確認。代理作成ではない。
- 同APIでbrand=null、workspace=Account A - Default Workspace（revo/MKA6Ncav）。チャットCONV-223のBrand Test／work1とは異なる。作成経路の実態を保つため変更していない。この差もあるため、受信結果の違いを経路だけの因果とは断定しない。
- timeline-entries.list（external、limit100）で公開コメント0件、次ページなしを確認。手動・自動を含め、この照合時点で公開返信なし。追加返信は送信していない。
- チャットCONV-223は引き続き不可逆変換の操作時確認待ち。今回のユーザーの「別ブラウザでログインした」は変換承認とは扱わない。
- メールの確認対象：TKT-361／EU PORTAL RECEIPT 20261218（受付のみ）、CONV-223／EU CHAT RECEIPT 20261218（CX自動返信あり、まだチケット化前）。受信確認はユーザーが行う。

### ユーザー提供の受信メール照合：CONV-223／TKT-361

ユーザーが2通の受信メール本文を提示。本文内の宛先・通知イベントから、次のように分類する。Gmailの「To 自分」表示だけで+eu宛とは判断しない。

| 対象 | 受信表示時刻 | 本文内の宛先 | 実際の通知内容 |
| --- | --- | --- | --- |
| CONV-223 | 12/18 17:58 | konchangakita+eu@gmail.com | Brand Test CXエージェントの公開チャット返信。EUの初回投稿とCX返信を収録 |
| TKT-361 | 12/18 18:02 | konchangakita@gmail.com | 「Support pilot EUがTKT-361をあなたに割り当てました」。担当者割り当て通知 |

CONV-223は会話作成17:52頃から約6分後、TKT-361は作成17:56:14から約6分後の受信表示。送信・配送ログの計測値ではなくユーザー提示の受信時刻に基づく概算。

TKT-361のメール件名は「[kon-jp] TKT - 【受付経路比較・ポータル】EU PORTAL RECEIPT 20261218が更新されました。」だが、本文は担当者割り当て。宛先は+euではなくDev側のkonchangakita@gmail.com。リンクもapp.devrev.ai/kon-jp/works/TKT-361。したがって、これを顧客本人への受付メール成功とは分類しない。

今回、担当者向け割り当てメールが実際に届くケースは確認できた。ただしTKT-357/358が未着だった原因が解消したことや、それらの送信成功を示すものではない。顧客受付の調査を優先し、スタッフ通知の追加試験は行わない。

現時点の結論：チャットへのCX返信通知の+eu到達は確認済み。標準ポータルでの本人作成TKT-361については、+eu宛の作成受付メール到達は未確認。両経路のチケット作成受付メールが比較完了したとは扱わない。CONV-223はチケット変換の承認待ちであり、ユーザーによるメール本文の提示を変換承認と解釈しない。

## ポータル作成時の自動受付パイロット：WF-83

ユーザーから「＋チケットで作成した時点で顧客本人+euに受付メールが届くように進める」と指示を受け、独立フロー「EU Portal Receipt Pilot」（workflow/83、version83.1）を作成・有効化した。既存WF-48、Email Integration、顧客通知の組織設定、アプリコードは変更していない。

### 適用条件と処理

- 起点：devrev.ticket_created。
- AND条件：source_channel=portal、reported_byが1名でrevu/30u23epL、件名が「【受付自動通知テスト】」で始まる。
- 標準ポータルの実際の作成結果はbrand=nullなので、ブランド条件は採用していない。Brand Testのspace内で管理するが、space所属をチケットのブランド条件とは混同しない。
- 処理：devrev.add_comment、objectは起点のチケットID、visibility=external。受付番号はイベントのdisplay_idを差し込む。
- 受付文：`【自動受付】お問い合わせを受け付けました。受付番号：TKT-362。担当者が内容を確認し、順次ご連絡いたします。受付メールの検証用メッセージです。`（番号はチケットごとに変化）。
- 作成APIは201も成功として扱う。space DONはidentity名前空間のspace/KpFMnmon。誤ったcore名前空間への作成要求は400で拒否された。その後はタイトルによる既存フロー照合・保存したIDで再利用し、同名フローを重複作成していない。

### 実画面・実APIのセルフチェック

+euでログイン済みの標準ポータル（kondou Chromeプロファイル）の「＋チケット」から作成。

| 項目 | 対象一致 | 対象不一致 |
| --- | --- | --- |
| チケット | TKT-362 | TKT-363 |
| 件名 | 【受付自動通知テスト】EU PORTAL AUTO ACK 20261218 | 【受付対象外テスト】EU PORTAL NO AUTO ACK 20261218 |
| 作成日時JST | 12/18 18:44:33.992 | 12/18 18:44:51.025 |
| 作成者・報告者 | +eu本人 | +eu本人 |
| source_channel | portal | portal |
| API照合時の公開コメント数 | 1 | 0 |

TKT-362の公開コメントは18:44:35.543111 JST、作成から約1.55秒後。作者はsvcacc/172「Workflow - 83」。本文の受付番号TKT-362、外部公開、サービス主体による投稿をassertで確認。管理PATによるDevユーザー返信は行っていない。EU本人のポータル詳細画面にも同一受付文が表示された。

TKT-363は件名条件だけを変えた比較対象。同じ本人・portalチャネルで、公開コメント0件・次ページなしを確認。WF-83の状態はAPIでactive。手動の公開返信は両方とも投稿していない。既存TKT-361に後付け返信はしていない。

### 到達確認と残事項

自動受付コメントの実行成功と顧客本人の画面表示までは確認済み。+euへのメール送信／配送成功はコメント作成だけでは断定せず、TKT-362に対するユーザーの受信確認を依頼した。確認するのは+eu宛かつ「【自動受付】」を含むメールで、konchangakita@gmail.com宛の担当者割り当て通知とは区別する。

現在は専用件名に限定したパイロット。通常の件名を含む+euの全ポータル作成への拡張はまだ行っていない。まず自動処理主体でも現在の通知経路からメールが届くことを確定させる。届かない場合はサービス主体の通知条件を切り分ける。独立した重複抑止ストア・同時再試行の排他までは未実装であり、1件試験の結果をexactly-once保証とは扱わない。停止はworkflows.update-statusでWF-83をpausedにする。既存の全体フローを止める必要はない。

### TKT-362未着報告と既読条件の切り分け

ユーザーからTKT-362のメールは見当たらないとの報告。自動コメント成功をメール成功とは扱わず、パイロットの通常件名への拡張は行わない。

notifications実装（cdf7a0e3dec61a9dd805710afe58fa34035db9d9）のinternal/service/external/email.goでは、送信時に通知がREAD／READ_DELETED／ARCHIVEDなら送信を省略する。internal/infra/cdc/notifications_event_consumer.goでも既読の更新は再送対象にならず、送信タスクは遅延実行される。TKT-362は作成直後にEU本人の詳細画面で受付文を表示していたため、セルフチェックの閲覧が通知を既読にし、遅延メールを抑止した可能性がある。TKT-362の本人向け通知状態や送信ログを取得できていないので原因確定とはしない。

同consumerのisEmailNotifiableの引数actorDONは呼び出し元ではnotif.UserDon、つまり受信者である。sysuser/svcaccの除外を「投稿者がサービス主体ならメールが届かない」と誤読しない。static_preference_evaluator.goでは受信者がRevでコメント通知ならhighとなる分岐がある。Email Integrationのenable_bot_replies_emailsとは別経路なので、inactiveなIntegrationの設定を変更して解決したとはしない。

次の比較は既存WF-83を変更せず、+eu本人がポータルで「【受付自動通知テスト】EU PORTAL UNREAD CHECK」を作成後、完了画面の「チケットを表示」を押さず顧客詳細を開かない。照合は管理APIで行い、本人向けの既読操作を避ける。Chromeではユーザーによる別操作が続きネイティブUI操作が中断されたため、競合操作を止め、作成だけユーザーへ依頼中。今回新しい比較チケットはまだ作成していない。

未読の比較でメールが届いても、「受付メールを常時送る」という要件には条件付きとなる。既読状態に関係なく送る必要があれば、未読通知の転用ではなく、専用送信接続を使う明示的な受付メール送信を検討する。

公開資料：[Updates](https://support.devrev.ai/en-US/devrev/article/ART-21852) はメールを未読の場合に約5分遅延で送ると説明。[Customer email notifications](https://support.devrev.ai/en-US/devrev/article/bdTvezeR-customer-email-notifications) はチケット返信通知と会話のオフライン返信通知を区別している。

### 時間を空けた未閲覧再テスト：TKT-364

ユーザーの再実行指示により、+eu本人のログイン済み標準ポータルの「＋チケット」から1件作成。件名は「【受付自動通知テスト】EU PORTAL UNREAD RETEST 20261218」。受付完了画面で停止し、「チケットを表示」は押していない。顧客側の新規チケット一覧・詳細の閲覧、追加返信、既読／未読変更はしていない。WF-83の条件やメール設定は変更なし。

管理APIでworks.listから件名を完全一致で特定し、timeline-entries.listを照合。

- チケット：TKT-364。
- 作成日時：2026-12-18 20:04:16.397 JST（11:04:16.397 UTC）。
- created_by／reported_byは+eu（revu/30u23epL）、source_channel=portalをassertで確認。
- 外部公開コメントは1件、次ページなし。作者svcacc/172（Workflow - 83）、受付番号TKT-364入り本文。
- 自動受付投稿時刻：20:04:17.417369 JST。作成から約1.02秒。
- API確認はDev管理側で実施し、EUセッションの既読を変更する操作はしていない。ただしEU向け通知レコードの未読状態そのものは未取得なので、未読をAPIで証明したとは扱わない。
- メール受信確認先：konchangakita+eu@gmail.com。TKT-364／EU PORTAL UNREAD RETEST 20261218／「【自動受付】」で照合する。受信確認はユーザー側。今回もコメント成功だけではメール送信／到達成功とは断定しない。

### 受信報告の訂正：TKT-362／363は18:49頃に+euへ到達

ユーザーが後から受信箱を確認し、18:49ごろに+eu宛で以下のメールを受信していたと報告した。

- TKT-362：`[kon-jp] Update on TKT-362 - 【受付自動通知テスト】EU PORTAL AUTO ACK 20261218`
- TKT-362：`[kon-jp] TKT - 【受付自動通知テスト】EU PORTAL AUTO ACK 20261218が更新されました。`
- TKT-363：`[kon-jp] TKT - 【受付対象外テスト】EU PORTAL NO AUTO ACK 20261218が更新されました。`

TKT-362の「未着」は、このユーザー報告をもって到達済みに訂正する。作成18:44:33／自動返信18:44:35から受信表示18:49頃まで約5分。これは即時受付メールではなく遅延通知としての到達実績であり、配送時間の保証ではない。今回の報告は+eu宛であり、TKT-361で提示されたkonchangakita@gmail.com宛の担当者割り当てメールとは別の確認結果。

TKT-362のUpdate on件名は顧客返信通知の形式と整合し、自動受付公開返信をメールにつなげる方式の到達実績とする。ただし本文は今回未提示なので、「【自動受付】」本文・番号が収録されていることまでは未照合。残りの「が更新されました」2通のイベント種別は、件名だけで割り当て／受付／その他更新と断定しない。特にTKT-363は自動コメント0件の対照ケースであり、この更新メールをWF-83の誤発火とは扱わない。

TKT-362は作成後にEU本人の詳細画面を開いたにもかかわらず受信していた。したがって、前節の「その閲覧が既読化して今回のメールを抑止した」という仮説はこの事例では裏付けられない。ソース上の既読送信抑止条件の存在と、実際にどの通知が既読となったかは区別する。TKT-364は未閲覧比較として作成済みだが、本報告は362／363に関するものであり、364の到達確認には流用しない。

WF-83は検証用件名に限定したまま。今回の受信報告を理由に設定変更・追加送信・適用範囲拡張はしていない。

### 未閲覧再テストの受信確認：TKT-364

ユーザー報告により、TKT-364に関する次の2通が20:09にkonchangakita+eu@gmail.comへ到達したことを確認。

- `[kon-jp] Update on TKT-364 - 【受付自動通知テスト】EU PORTAL UNREAD RETEST 20261218`
- `[kon-jp] TKT - 【受付自動通知テスト】EU PORTAL UNREAD RETEST 20261218が更新されました。`

作成20:04:16.397／自動受付コメント20:04:17.417から、受信表示20:09まで約5分。TKT-362（顧客詳細を閲覧）・TKT-364（詳細未閲覧）の両方で、専用ワークフローの公開受付返信後に+euへのUpdate on通知が到達した。閲覧有無が今回の到達を分けたという証拠は得られず、実測は遅延通知の動作と整合する。

受信メール本文は今回未提示なので、本文内の受付文差し込みまでは未照合。「更新されました」の通知イベント種別も件名だけでは確定しない。2通届くため、受付返信通知と別の更新通知を区別し、重複して見える顧客体験は通常運用への拡張前に整理する。

現状の到達実績：portal作成 → WF-83による約1〜2秒後の公開受付コメント → 約5分後の顧客メール受信。即時のトランザクション受付メール送信ではない。WF-83は引き続き+eu・portal・検証用件名に限定。通常件名への拡張、通知の抑制、追加チケット作成は本受信報告を受けて実施していない。

## 通常件名への拡張と2通の違いの確定（WF-83.2）

ユーザーの指示により、WF-83の公開済み83.1から新バージョン83.2を作成し、件名接頭辞の制限だけを撤去。受付文の末尾「受付メールの検証用メッセージです。」も除去した。APIで83.2=published／83.1=archived、フローactiveを確認。

維持したAND条件：source_channel=portal、reported_byが1名、そのIDがrevu/30u23epL（+eu）。SI／OPや他顧客、チャット／管理API作成へ対象を広げていない。既存チケットへの遡及投稿なし。Email Integration・組織通知設定・担当者の通知設定は変更していない。

更新方法：`workflow-versions.create {workflow: <WF-83>, version: <83.1>}`でドラフトを複製し、複製されたticket_created_1の_filterとadd_comment_1のbodyをworkflow-steps.update。保存後に_filterが予定の条件と完全一致しtitle条件がないことを照合し、workflow-versions.publishで83.2を公開した。公開済み83.1のステップを直接編集していない。

現在のフィルター式：

```text
($t := $get('ticket_created_1', 'output'); $t.source_channel = 'portal' and $count($t.reported_by) = 1 and $exists($t.reported_by[($type($) = 'object' ? id : $) = 'don:identity:dvrv-jp-1:devo/6M2YuzjOnn:revu/30u23epL']))
```

新規チケットの受付本文は`【自動受付】お問い合わせを受け付けました。受付番号：<display_id>。担当者が内容を確認し、順次ご連絡いたします。`。投稿主体は引き続きsvcacc/172「Workflow - 83」。Dev PATを返信認証として使っていない。

### 通常件名での実画面／実API検証

- チケット：TKT-365、件名「記事の閲覧方法について」。本文に合成問い合わせであることと識別子EU-NORMAL-ACK-20261218を記載。
- +euの標準ポータルで作成フォームから送信し、受付完了画面で停止。詳細を開かず、手動追加返信なし。
- 作成日時：2026-12-18 21:03:27.841 JST（12:03:27.841 UTC）。
- 管理APIでcreated_by／reported_byが+eu、source_channel=portalをassertで確認。
- 公開受付コメント1件、次ページなし。21:03:28.886330 JST、作成から約1.04秒後。作者Workflow - 83、番号TKT-365、検証用末尾文がないことをassertで確認。
- 通常件名での自動処理は成功。その後ユーザーから、TKT-365の受付メールも+euへ届いたと報告を受け、到達確認済みに更新。今回の受信時刻は未提示のため、365も約5分だったとは断定しない。

### 2通は同じ顧客への重複受付ではなかった

ユーザーがTKT-364「更新されました」メール本文を提示し、次の違いが確定した。

| 件名の形式 | 本文の通知 | 宛先 |
| --- | --- | --- |
| `[kon-jp] Update on TKT-364 - …` | Workflow - 83による番号入り公開受付返信 | konchangakita+eu@gmail.com（顧客Rev） |
| `[kon-jp] TKT - …が更新されました。` | Support pilot EUがTKT-364をあなたに割り当てました | konchangakita@gmail.com（担当Dev） |

Gmailでは+アドレスと通常アドレスが同じ受信箱に集まるため2通に見えていた。DevRev上は顧客宛と担当者宛の別通知である。先の「362／364の2通とも+eu宛」というユーザー報告に基づく仮置きは、この本文の宛先によって訂正する。

ネイティブChrome接続時にも、既に表示されていたGmailのTKT-364受付メール本文に、宛先+eu・番号入り受付文が表示されていた。一覧の362／363／364の更新通知にも割り当て文と通常アドレス宛の記載が見え、同じ区別と整合。新しい受信メールの到達チェックはユーザー側に委ね、メール返信・転送・削除・通知停止はしていない。

2通の違いを確認する目的で、担当者メールを止める変更は不要。今回も停止していない。対象外だった363に更新通知が届いたことは、自動受付フローが誤発火した証拠ではなく、通常の担当者割り当て通知だった。

停止はWF-83をpausedにする。検証用件名へのロールバックが必要なら、保存した83.1を元に新しいドラフトを作成し、差分確認後に公開する。旧セットアップ用一時スクリプト（83.1を想定）をそのまま再実行しない。今回アプリコード変更・デプロイなし。本記録はユーザーの指示によりコミット対象とする。

## PLuG会話のチケット化そのものによるメール検証（2026-12-19）

ユーザーの明示指示により、以前確認画面で保留していたCONV-223のチケット変換を実行。管理画面の確認「進む」からJOB-274が開始し、画面で進捗100%・完了を確認した。顧客本人のポータル／PLuG詳細は開かず、追加メッセージや返信は投稿していない。

- 変換先：TKT-366「Ticket created from conversation CONV-223」。
- チケット作成日時：2026-12-19 11:33:05.631 JST（02:33:05.631 UTC）。
- created_by：管理Dev devu/1。既存会話を標準UIで変換したもので、+euが新しいチケットフォームを送った経路ではない。
- reported_by：konchangakita+eu@gmail.com（revu/30u23epL）。
- source_channel：plug。brand：Brand Test（brand/1）。workspace：work1（revo/1Fsq9ZcVN）。担当者：Unassigned（svcacc/3）。
- works.getでTKT-366のlinksにis_converted_from→conversation/223、conversations.getでCONV-223のlinksにis_converted_to→ticket/366を確認。会話はstage=archived、state=closed。
- 両者のexternal timelineを管理APIから取得し、次ページなしを確認。チケット側の公開コメント2件は、12/18 17:52:05のEU初回投稿と17:52:12のCXエージェント返信という既存履歴で、時刻・投稿者も一致。
- 12/19 11:32以降の新しい公開コメントは会話・チケットとも0件。ポータル用受付WF-83はsource_channel=portal限定なので、このplugチケットに受付文は入っていない。
- 新たな再割り当て、ステージ変更、公開返信、通知設定変更、メール送信API呼び出しはしていない。変換に伴う会話アーカイブ等の自動変更とは区別する。

メール確認先は+eu。照合するのは12/19 11:33以降のCONV-223またはTKT-366に関するチケット化通知。12/18のCX返信メールや通常アドレス宛の担当者通知と区別する。メールの受信確認はユーザー側。ジョブ完了・相互リンク・報告者の確認はメール配送成功の証拠とは扱わない。変換完了時点では到達確認待ち。その後、ユーザーから時間経過後も未着との報告を受けた（次節）。

### TKT-366未着後の通知条件照合

ユーザーから時間経過後も未着との報告。ブラウザ再ログインなしで管理APIと現行ソースを照合した。

- 実API：Convergence active、ticket_conv_link=true。顧客へのリンク通知の設定自体はON。notify_ticket_status_change_to_revuser=trueはステージ変更用で、作成受付を意味しない。
- 実API：CONV-223→TKT-366はis_converted_to、逆方向はis_converted_from（link/357）。通常のis_related_toではない。
- 現行ソース：devrev-snap-ins/devrev-converge/code/src/functions/convergence_handler/post_to_conversation.tsのtriggerAutomationSwitchはticket_conv_link=trueに加え、link.type=is_related_to、source.type=conversation、target.type=ticketを要求する。この条件に一致すると会話へリンク通知文を投稿する。今回の変換リンクは条件外。
- 時間経過後のexternal timeline再取得でも、両オブジェクトに存在する公開コメントは12/18のEU初回投稿とCX返信のみ。変換開始後の新しい公開コメント0件、次ページなし。通知コメントが増えない結果は、リンク種別の条件差と整合する。
- 現行ソースとkon-jpに実際に配置されたSnap-inコードの完全一致や内部実行ログは未確認。そのため「配送障害がない」「実行時にこの分岐で除外された」とログで確定したとは言わない。管理APIでメール送信ログを確認できたわけでもない。

判断：通常リンク時の通知設定がONでも、チケットへの変換で同じ通知が出るとはいえない。今回の標準変換だけでは顧客メールの生成・到達を確認できなかった。確実にチケット化受付を通知するには、変換リンクと+eu／Brand Testを条件とする専用受付フローを設計するのが次の候補。ポータル専用WF-83のportal条件を単に外して広げない。リンクの付け替えや追加返信による再送は本検証では実施しない。

照合ソース：devrev/devrev-snap-ins、cf4d175641ad70364902680132deec48d1b7b4bc（上記ファイルblob SHA 43b28ca9a16ca181a65be363249922df4012a67c）。内部ソースの転載なし。追加送信・設定変更なし。公式仕様照合資料と併せてユーザーの指示で記録をコミットする。


## 分類修正：標準受付と自動返信を利用した通知

ユーザー指摘に基づき、冒頭と仕様照合一覧を修正。WF-83による362／364／365の到達は独自の自動返信＋標準返信通知の検証成功であり、標準のチケット作成受付メール成功ではない。過去の実測値や到達報告は変更せず、起点の分類を訂正した。ポータル作成のみの361は顧客標準受付未確認、返信なしの変換366は未着、通常リンクは実送信未検証。新たな設定変更・送信・コミットなし。

## TKT-365の顧客追加返信→社内通知試験（初回は認証段階で停止、後日再開）

ユーザーの指示で、+eu本人の追加返信から担当者メールを試験しようとした。管理APIのworks.getではTKT-365の担当者はdevu/3（konchangakita@gmail.com）、source_channel=portal、報告者に+euが含まれることを確認。

本番サイト/support/への認証用HTTPアクセスは403。代わりに5分の検証用AATから+euの短命Revセッションを取得し、JWT subjectがrevu/30u23epLであることを確認したが、本人のinternal/timeline-entries.listは403で拒否された。返信投稿に進まず、権限拡張もしていない。検証用AATはtoken_hint=staff-mail-eu365-short-auth-20261219で1件を特定し、auth-tokens.delete成功で失効。新規サービス主体が作成される方式であり、その主体を既存本番AATと同じ権限とは扱わない。

管理APIで識別子staff-mail-eu365-public-reply-20261219の公開返信が0件であることを照合。今回の追加返信は未投稿、担当者通知生成・メール送信・到達はいずれも未検証。担当者や通知設定の変更なし。認証経路を復旧してから再開する必要がある。ドキュメントのみ更新、コミットなし。

### 再起動後のブラウザ操作接続の復旧（2026-12-21）

Chrome DevToolsで開いたブラウザは、ユーザーの既存ログイン済みChromeとは別だった。標準ポータルの再ログインを繰り返し求める前に、接続経路を区別する必要がある。Chrome拡張経由のBrowser RuntimeをNode REPLで初期化し、`agent.browsers.list()`からChromeの「職場」プロファイルを取得。`browser.tabs.list()`は管理下のタブだけを返すため、空配列でも接続失敗とは扱わない。既存タブは`browser.user.openTabs()`で列挙し、返されたタブ情報をそのまま`browser.user.claimTab(tab)`へ渡して取得できた。OSの補助アクセスやAppleScriptによる操作は復旧に不要だった。

既存のカスタマーサイトには、既存のデモ用認証情報で+euとしてログインできた。ただし設定されたワークスペースはwork1で、TKT-365はAccount A - Default Workspaceに属するため、この画面の一覧には表示されなかった。ワークスペースや権限の変更は行っていない。

管理APIの再照合で、TKT-365のreported_byは+eu、owned_byはdevu/3（konchangakita@gmail.com）、source_channelはportalのまま。公開コメントは12/18のWF-83の自動受付1件だけで、次ページなし。今回の検証用追加返信は未投稿。接続できた社内管理画面もSatoruのものであり、担当者devu/3の通知一覧を確認した証拠とは扱わない。+euでログイン済みの標準ポータルがあるプロファイルの接続待ち。

### +eu本人の追加返信を投稿（2026-12-21）

ユーザーによるログイン済みタブ共有後、Chrome拡張経由で「konchangakita」プロファイルへ接続できた。標準ポータルのAccount A - Default Workspaceの一覧とSupport pilot EU表示を確認し、TKT-365詳細を開いた。既存公開履歴は自動受付だけで、検証返信が重複しないことを確認してから、次の公開返信を1件投稿した。

> 【社内担当者メール検証 EU365 20261221】追加で確認したいことがあります。記事一覧の検索方法をご案内ください。これは顧客返信による担当者通知を確認する合成メッセージです。

- 投稿時刻：2026-12-21 16:25:12.037944 JST（07:25:12.037944 UTC）。
- コメントID：ticket/365:comment/p2zqrgukvwo5a。
- 管理APIのexternal timeline取得で本文一致が1件、次ページなし、visibility=externalを確認。
- created_byはrevu/30u23epL、email=konchangakita+eu@gmail.comであることをassertで照合。Dev PATによる返信ではない。
- 社内通知の確認対象は既存担当者devu/3（konchangakita@gmail.com）。通知設定・担当者・ワークフローの変更なし。

担当者側DevRevのセッションはログアウト状態だった。Google認証画面への自動操作は自動承認レビューで拒否されたため、迂回せずユーザーに担当者としての手動ログインを依頼。現時点では担当者の通知生成・メール送信・配送成功は未確認であり、コメント保存成功と区別する。メール受信はユーザーが確認する。新たな返信を追加せず、この1件を対象に照合する。

### 担当者のアプリ内通知とメール設定の照合

ユーザーによる担当者側DevRevへの手動ログイン後、同じ「konchangakita」プロファイルの更新情報画面を接続し直した。アカウント画面のメール表示がkonchangakita@gmail.comであることを確認。Satoruの管理画面とは区別した。

- 「重要」かつ「未読」の通知一覧にTKT-365が表示された。今回の本文識別子「社内担当者メール検証 EU365 20261221」と、通知リンクのコメントID ticket/365:comment/p2zqrgukvwo5aがAPIで照合した返信と一致した。顧客の追加返信による担当者アプリ内通知の生成を確認済み。
- 同じ行には過去の割り当て通知もまとめて表示される。今回の新しい顧客メッセージ通知と、12/18の割り当て通知を区別した。通知リンク・チケット詳細・既読操作は実行していない。
- 担当者の通知設定画面で、「カスタマーメッセージがある場合」は重要、メールOFF。DOMのexternal_comment--channel--emailのaria-checked=falseを確認。
- 「誰かがコメントしたとき」もメールOFF（user_participation_comment--channel--email=false）。「自分が割り当てられたとき」はメールON（object_assignment--channel--email=true）。「自分のグループが割り当てられたとき」もメールON。メール列はDOMのcol-id=emailで確認した。隣の列はcol-id=mobileであり、アプリ内通知の有無とは混同しない。
- 通知設定は閲覧のみ。設定変更・追加投稿・担当者変更なし。Google認証画面への自動アクセスは再試行していない。

結論：顧客の追加返信→担当者アプリ内通知は今回実測で確認できた。一方、担当者の顧客メッセージ向けメール通知はOFFであり、割り当てメールONだけではこの返信のメール通知を有効化したことにならない。メール送信ログや配送ステータスを取得したわけではないため「未送信がログで確定」とは表現しない。メール到達は引き続きユーザー確認。次の送信試験を行う場合は、顧客メッセージのメール通知を明示的に有効化し、新しい識別子の返信で切り分ける。

### その後に確定した検証方針

ユーザーの指示により、アプリ内通知は記録にとどめ、検証対象を対応チームへのメールに変更。上記の個人向け通知ONによる再試験案は実施せず、DevRev Team機能の仕様と共通エイリアスへの直接送信を調査した。現在の方針は、ワークフローから共通メールエイリアスへ直接送る構成。[調査結果](support-team-email-options.md)と[必要な設定・検証計画](support-team-email-workflow-plan.md)を参照。計画整理後の設定変更・追加送信は未実施。
