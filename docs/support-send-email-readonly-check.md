# Send Email・送信元とヘッダーの読み取り確認

確認日：2026-12-22。対象kon-jp／Brand Test。引き継ぎ資料を読み、既存PATで内部GatewayのGETのみを実行した。設定変更、接続作成・認証、有効化、WF保存・実行、チケット作成、コメント投稿、メール送信、受信箱検索は行っていない。秘密値を記録していない。

## 結論

Email Integrationの標準操作 `email-integration.send_email` は定義を取得できるが、現状で利用可能とは確認できない。Snap-inはinactive、操作一覧は0件、必須Fromの選択候補は空、送信自動化許可はfalse。必須接続型での通常接続一覧も各0件だった。Gmail接続が全送信方式に必須なのではなく、この操作はDomain verification／Google email／Outlookのいずれかの対応接続を要求する。

共通アドレスへ文字列の宛先をそのまま渡す用途には制限がある。To／CcはDev・RevユーザーのID配列であり、生のメールアドレス、Group、Teamを受ける定義ではない。宛先をユーザーとして新設する案は今回実施していない。

## 実APIの基準値

| 対象 | 現在の値 |
| --- | --- |
| Email Integration | inactive、版0.0.159、object_version=370、modified_date=2026-12-21T07:36:10.19Z |
| 標準Send Email | operations.get=200、object_version=22。operations.list(namespace=email-integration)=0件、next_cursorなし |
| Gmail | active、版0.0.13、object_version=72、modified_date=2026-12-22T07:59:51.743Z |
| Send Customized Emails | draft、版0.0.6、object_version=2、modified_date=2026-06-19T07:09:51.551Z、send_emailsにreferenceなし |
| WF-83 | active、object_version=5、modified_date=2026-12-18T12:01:00.083Z、EU Portal Receipt Pilot |
| WF-84 | draft、object_version=1、modified_date=2026-12-22T08:14:48.276Z。再送・テストなし |
| Brand Test | brand/1、object_version=2。brands.getにemail／notification関連フィールドは返らなかった |

メール関連3 Snap-inは調査の前後でstatus・object_version・modified_date一致。WFはlistと正式IDでのgetが一致した。Brandに返る項目が少ないことから、別オブジェクトにあるブランド別設定まで不存在とは判断しない。

## 標準Send Emailの入力スキーマ

設定単位はWFステップ入力（実行時のメール指定）。型定義の可否と実送信での受理・到達は別。

| 項目 | APIで確認した可否・制約 |
| --- | --- |
| Fromアドレス | `from_email`必須、enum、今回`allowed_values=[]`。自由入力できる定義ではない。認証済み送信元の実際の選択候補は未確認 |
| From表示名 | `sender_name`任意text。Senderヘッダー指定とは別 |
| To | `to_emails`必須、array/id、id_type=[revu,devu] |
| Cc | `cc_emails`任意、array/id、id_type=[revu,devu] |
| Bcc | 入力欄なし。この操作で指定可能とは確認できない |
| Reply-To | `reply_to`任意text。Fromと別に入力可能 |
| 件名 | `email_subject`必須text。`prepend_ticket_id_to_subject`任意bool、既定false。ステップはインストール側の同名設定を読まないという説明あり |
| 本文 | `email_body`必須rich_text。HTML切替・HTML本文の項目もある |
| チケットへの返信連携 | `sync_object`任意、ticket/conversation ID。`recipient_updates`既定trueで返信からスレッド宛先を更新する説明あり。Reply-Toを任意に変えた場合の元TKT復帰は未検証 |
| Message-ID／In-Reply-To／References | 直接指定の入力欄なし。自動生成の具体値・実装は未確認 |
| Sender／Return-Path | 直接指定の入力欄なし。任意指定可能とは確認できない |
| 任意Xヘッダー／List-Unsubscribe等 | 入力欄なし。実メールに付くかは未確認 |
| 添付 | artifact ID配列、最大10、.emlはループ防止でブロックとの説明 |

操作の必須接続スロットは`dmarc`、optional=false。対応型は`email-integration.outlook`、`devrev-domain-verification`、`devrev-google-email`。一方Snap-in全体の接続定義はoptional=trueで`devrev-sendgrid`も含む。**Snap-in全体と個別操作の接続条件は同一ではない**。標準Send EmailにSendGrid接続を直接渡せると推論しない。

`keyrings.list?type_ids=<各型>`は上記操作対応3型それぞれ200、0件、次ページなし。include_privateは使っていない。現在の認証主体から見える接続が0件という結果であり、他人の非公開接続の不存在を意味しない。接続メタデータだけを対象とし、秘密値は取得していない。

## Email Integrationの保存設定と標準通知

設定単位は今回取得したSnap-in。以下はinactiveな保存設定であり、現に届く全標準通知の実効値とは断定しない。

| 設定 | 保存値／定義から分かること |
| --- | --- |
| Primary Email | `kon support <konchangakita+support@gmail.com>`相当。Name <address>形式で受信箱の表示名を設定する定義 |
| Additional Emails for Conversations | `second <konchangakita+second@gmail.com>`。今回のAdditional Emails for Ticketsは値なし |
| 投稿者名を送信者名に使用 | `use_commenter_name_in_from_address=false`。trueならログインユーザー名を送信者表示名にする定義 |
| 自動化からの送信 | `enable_bot_replies_emails=false`。公式資料でもWF・bot送信の必要設定として説明。別Gmail操作への支配までは確認していない |
| 顧客通知のFrom | `notifications_from_address=Disable Customer Notifications`。選択肢はnotifications@devrev.ai／Primary Email Address／Disable Customer Notifications |
| メールを既定チャネルにする | `is_email_default_channel=false` |
| 件名先頭にTKT ID | `prepend_ticket_id_to_subject=false`。インストール設定とWFステップ設定は別 |
| 件名変更時のスレッド維持 | `thread_emails_with_diff_subject=false`。ヘッダーそのものを編集する設定ではない |
| To固定／宛先削除制限 | `frozen_to_field=false`／`restrict_email_member_modifications=false` |
| 自動返信 | 最初の受信メールへの返信という定義。send_auto_replies_to=Customers、auto_reply_recipients=All email members。ポータル起票受付の存在証明に使わない |
| Brand／default_keyring | 保存入力は値なし。default_configurationにext_comm_channel_instance/1への参照あり。参照先の個別設定は今回未取得 |

標準顧客通知の公式説明は、既定送信元をnotifications@devrev.ai、Primaryへの切替または通知OFFを説明する。公開返信、Convergenceリンク、独自WF-83による公開投稿を同じ作成受付通知として扱わない。[Customer email notifications](https://support.devrev.ai/en-US/devrev/article/bdTvezeR-customer-email-notifications)

標準Dev通知については、今回取得したSend Emailや顧客通知From設定から、担当者向け通知のFrom・Cc・Reply-To等を任意変更できるとは確認していない。Convergence固有のヘッダー設定も未確認。別の通知経路の設定を流用して結論しない。

## 認証・エンベロープとスレッド

公式セットアップは、独自ドメインのEmail service接続で画面提示のDNS 6レコードを登録・検証する手順を説明する。Custom Mail Fromは接続単位で追加DNSが必要。標準Send EmailノードにReturn-Path文字列を直接入力する機能とは異なる。Google方式は送信権限のあるGoogleアカウントを接続する。今回、DNSやOAuthの変更・検証開始はしていない。[Email integration setup](https://support.devrev.ai/en-US/devrev/article/6wKevq_g-email-integration-setup)

公式説明ではReferences／In-Reply-Toと件名がスレッド判定に関係する。ただし、それらを標準Send Emailのノードから直接指定する欄はなかった。[Email integration](https://support.devrev.ai/en-US/devrev/article/3mePrOJO-email-integration)

実際のFrom、Sender、Return-Path、Message-ID、DKIM署名ドメイン、Authentication-Results、SPF／DKIM／DMARC、List-Unsubscribeは、既存メールの原文が提供されるまでは未確認。表示名やスキーマだけでは確定しない。ヘッダー取得のための追加送信も受信箱検索も行っていない。

## Gmailとの比較（今回の実API）

Gmail SendEmailは別操作。to／cc／bccはtext、subject必須、fromは接続アカウントが送信権限を持つアドレスという明記あり。replyTo、inReplyTo、references、threadIdの入力がある。Message-IDそのもの、Sender、Return-Path、任意ヘッダーの直接入力欄はない。From表示名専用欄もなく、from文字列での表示名形式の受理は未検証。

必須接続は`auth_token`、型`airdrop-gmail-mcp-snap-in.gmail_oauth_connection`。Email IntegrationのGoogle接続型とは別。宛先がgmail.comや+アドレスであるだけではGmail操作やGmail接続を必須にしない。WF-84の既送信1通は再送していない。

## セルフチェックと残る確認

- 200のスキーマ取得と、利用可能操作一覧・Snap-in状態を別々に照合した。
- operations.list(email-integration)、keyrings.list各型、brands.list、workflows.listはいずれも次ページなしを確認した。
- 初回のkeyrings.list複数型のエンコードとbrands.listのlimit指定は400だった。単一型別／limitなしで再取得し200になった。エラーを0件の証拠に使っていない。
- WFのcore名前空間によるgetは404、automation型による試行は400。workflows.listで正式なintegration名前空間のworkflow IDを取得し、get=200で照合し直した。
- devrev namespaceのoperations.listは次ページがあったため、全操作に接続不要Send Mailが存在しないとは判断していない。今回、標準Send Emailとして直接確認した対象はEmail Integrationの操作。
- APIの存在確認のためにoperation.executeやWFテストを呼んでいない。送信権限の実行可否、プロバイダー送信・配達成功は未検証。
- Brand別／個別チャネル設定、Dev標準通知、Convergenceの全ヘッダーの設定可否は今回のAPI結果では確定していない。

次の通知実測ではWF-83を停止・編集せず、現行WF条件を読み直したうえで対象外の既存テスト主体を使う案を優先する。既存条件が過去資料どおり「portal・単独報告者+eu」なら、+eu以外の既存テスト報告者を使い、Brand・workspace・担当はそろえる。条件を確実に外せない場合は新規イベントを作らず、停止等の変更案を先に提示する。今回の読み取り作業では条件の再取得・試験開始はしていない。
