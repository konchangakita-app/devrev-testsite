# 顧客通知の標準仕様とkon-jp検証結果

公式資料照合：2026-12-19。設定変更・チケット作成・追加返信なし。各機能の分類は下記のとおり。管理APIで配置先の送信ジョブ／配送成功を確認した資料ではない。

## 検証結果の分類（自動返信と標準受付を分離）

**「チケットを作成した」イベントだけの顧客向け標準受付メールは未確認。WF-83による到達は、独自に公開返信を生成した結果であり、標準受付メールの検証成功には数えない。**

| メールの起点 | 分類 | 実検証の結果 |
| --- | --- | --- |
| ポータル作成そのもの（返信なし） | 標準受付の有無を確認する試験 | 361で公開返信0件。顧客本人への標準受付は未確認。担当Devへの割り当て通知は別 |
| チケットへの公開返信 | 標準の返信通知 | 360でOP Revの返信が+euに到達 |
| PLuGへのCX返信 | 標準の会話返信通知（CX接続設定とは別） | 222／223で+euに到達。チャット作成そのものの受付とは数えない |
| 会話とチケットの通常リンク | Convergenceのリンク通知 | 公式・実装照合のみ。実送信は未検証 |
| 会話のチケット化のみ（追加返信なし） | 標準変換での通知有無を確認する試験 | 223→366は変換成功、新公開返信0件。顧客メールはユーザー報告で未着 |
| ステージ変更 | Convergenceの顧客通知 | 未検証 |
| CSAT | CSAT Snap-inによる通知 | 未検証。変換時には送らないという公式記載あり |
| 受信メールへの自動返信 | Email Integration／Auto-replyの機能 | 未検証。ポータル作成とは別経路 |
| ポータル作成→独自の公開自動返信 | 独自WF-83＋標準の返信通知 | 362／364／365で+eu到達。返信通知を利用した受付連絡としてのみ成功と記録 |

WF-83の処理は「作成検知→条件判定→受付文の公開返信」。メールを直接送る処理ではない。公開返信が生成されてから標準の返信メール通知に進むため、作成そのものの受付通知と区別する。現時点で顧客メールの基本パターンをすべて実証済みとはしない。

## 公式仕様との照合：通知条件・送信先

| 操作 | 標準機能の条件・送信先 | Convergence | 独自ワークフロー／kon-jpの結果 |
| --- | --- | --- | --- |
| ポータルで新規作成 | 公式Email integrationはポータル送信後の「返信に対するメール」を説明。作成だけで顧客本人に受付メールを必ず送るとは記載していない。担当者の割り当て通知は別系統で、割り当てイベントと本人設定に依存 | 導入だけで全作成の受付メールが保証されるとは確認できない | WF-83.2がportal・単独報告者+euを条件に公開受付文を追加。件名制限なし。365の通常件名でも+eu到達確認済み。この結果は上表の独自自動返信による通知として分類し、標準受付の成功には含めない |
| チケットの顧客向け公開返信 | 顧客への返信が起点。返信内容を顧客へメール通知。内部ディスカッションを同じ対象としない。報告者・メール参加者等の関係と実際の宛先設定を確認する | 通常の公開返信メール自体をConvergence専用とはしない | 標準返信の実証は360のOP Rev公開返信。362／364／365は独自WFの自動返信利用例として別枠に記録 |
| PLuG会話への返信 | 顧客がオフラインになっているときの会話返信を顧客へメール通知。チャット送信だけ・ログインだけをトリガーとしない | この返信メール自体はConvergence専用ではない | 222／223でCX返信の+eu到達を確認。CX返信を生成するBrand Testエージェント接続は独自設定。メール配信と返信生成を区別 |
| 会話とチケットの通常リンク | 標準機能だけのリンク通知メールとしては扱わない | 公式Customer email notificationsはConvergence導入組織向けに、既存会話へチケットをリンクした際、チケット番号を含む顧客通知を説明。設定で対象機能が有効であることが必要 | kon-jpはactive／ticket_conv_link=true。現行実装ではis_related_to、source=conversation、target=ticketを要求。通常リンク自体の実メール到達試験は未実施 |
| PLuG会話のチケット化 | 公式変換仕様は、元会話のアーカイブ、メッセージ等の引き継ぎ、外部メンバーを報告者へ設定、PLuG内で番号・基本情報表示を説明。変換時メールは明記なし。CSATは変換によるアーカイブでは送らないと明記 | 通常リンク通知の説明を変換にも適用できるとはいえない | 223→366はis_converted_to/from、source_channel=plug。追加返信なし、新公開コメント0件、ユーザー報告でメール未確認。WF-83のportal条件外。変換用の独自通知フローは未作成 |

「公式にメールの記載なし」は「絶対に送信されない」の断定ではない。通常リンク通知と変換通知の違いについて、現行ソースの条件差と実API結果が整合したという証拠を添える。配置済みSnap-inの実行ログまでは未取得。

## 宛先の読み方

- 顧客通知：チケットのreported_by、メール参加者（Email members）、To/CC等の顧客関係を確認。公式の説明は、すべての共有先・Revグループ全員への一斉メールを保証しない。今回の顧客はkonchangakita+eu@gmail.com。
- 会話通知：会話の顧客／参加者が対象。今回+eu。通知の受信者を会話の担当Devと混同しない。
- 担当者通知：個人の割り当て先、または担当グループの対象メンバー。個人設定・通知優先度・チャネル・購読等の条件がある。created_by、reported_by、owned_byは別の役割。
- 「Update on TKT-364」は+eu宛の受付文を含む顧客返信通知。「…が更新されました」は本文「あなたに割り当てました」、宛先konchangakita@gmail.comの担当Dev通知だった。同じGmail受信箱に到達しても、DevRev上の受信ユーザーは異なる。

## 送信元・時刻・設定上の注意

件名・Fromは組織設定等で変わるため、件名だけで宛先やトリガーを決めない。公式は既定送信元やEmail Integrationでのカスタマイズを説明するが、今回の実メールFromはcomputer@notifications.devrev.aiだった。

公式Updatesは未読の重要通知について約5分遅延のメールを説明する。これを全顧客通知・メール直接送信の共通SLAとはしない。kon-jpの362／364は約5分後に実到達。365も到達したが受信時刻は未提示。362と364は閲覧有無にかかわらず到達しており、今回の未着を閲覧抑止で説明する仮説は採用していない。

Email Integrationの受信メールAuto-replyは「新しいメールを受信」が起点。ポータルでの新規作成やPLuGの初回送信と同一視しない。Allow automations to send emailsは同Integrationでworkflow／bot送信を使う場合の許可設定であり、すべての標準通知を支配する一律のスイッチとは扱わない。

kon-jpではEmail Integrationがinactiveで、保存されたDisable Customer Notificationsと実効的な顧客通知停止は一致していなかった。従来の実APIで組織disable_default_rev_emails=falseを確認。inactiveなSnap-inの保存値だけを見て「顧客通知は無効」と判断しない。今回設定の再保存・有効化はしていない。

## 公式資料

1. [Customer email notifications](https://support.devrev.ai/en-US/devrev/article/bdTvezeR-customer-email-notifications)：顧客へのチケット返信、オフライン会話返信、Convergenceによるリンク・ステージ通知。送信元・件名は設定で変化。
2. [Email integration — End user email experience](https://support.devrev.ai/en-US/devrev/article/3mePrOJO-email-integration)：ポータル投稿後の返信メールと送信元、エージェントの通知設定。
3. [Email integration](https://support.devrev.ai/en-US/devrev/article/ART-21843)：Reported by／Email members／To・CC等の参加者と、メールの配送状態。
4. [Convergence](https://support.devrev.ai/en-US/devrev/article/qR1VuAs7-convergence)：リンク先会話への投稿等の自動処理。設定可能なSnap-inで、独自WF-83とは別。
5. [Conversation to ticket conversion](https://support.devrev.ai/en-US/devrev/article/sYVCWaPV-conversation-to-ticket-conversion)：通常リンクとの相違、変換での引き継ぎ、PLuG表示、CSAT対象外。
6. [Updates](https://support.devrev.ai/en-US/devrev/article/ART-21852?job=5091960004&jobsPage=2)：購読・優先度・メールチャネル・未読時の遅延。追跡パラメーターを除いたURLは本照合時のopenでは取得エラーとなったが、検索結果で本文を照合。
7. [Email integration settings](https://support.devrev.ai/en-US/devrev/article/FuB1xNSr-email-integration-settings)：受信メールAuto-reply、送信者設定、automation許可。

一部記事は検索インデックスでは本文を取得できたが、直接openは取得エラーとなった。公式資料だけからis_related_toのAPI値まで読み取れたわけではない。値の差は次の実装補足に基づく。

## 実装・実データによる補足

Convergence現行ソースのpost_to_conversation.tsはticket_conv_linkとis_related_to等を判定。実装照合：devrev/devrev-snap-ins、cf4d175641ad70364902680132deec48d1b7b4bc、ファイルblob43b28ca9a16ca181a65be363249922df4012a67c。これは公式公開仕様とは別の技術的補足であり、内部コードは転載しない。

詳細な実API検証・設定履歴・停止／復旧手順は[support-email-notification-validation.md](support-email-notification-validation.md)を参照。本整理では設定・フロー・チケット・メッセージを変更していない。前回の整理はコミット済み。今回の修正は分類の明確化のみで、新しい送信試験・設定変更・コミットは行っていない。
