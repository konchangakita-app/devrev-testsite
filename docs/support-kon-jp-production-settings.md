# kon-jp 本番用設定一覧

調査日: 2026-12-16（JST）。状態: **専用Revグループ・初期3ユーザー・合成A/B記事をDevRevへ設定済み。Webサイト側は未適用・未デプロイ。**

[機械照合用JSON](config/support-kon-jp-production.json)に、確認したID・候補・未設定項目と、全機能無効の追加設定案を保存した。[初期設定と実API検証結果](support-kon-jp-initial-provisioning.md)も参照。このJSONは台帳であり、アプリが自動で読む設定ファイルではない。proposed_settingsだけでも、そのまま本番へ一括投入しない。既存のアカウント・資格情報を上書きする完全な環境設定ではない。

## 対象と反映状況

| 項目 | 確認値 |
| --- | --- |
| DevRev組織 | kon-jp |
| Tenant | `dvrv-jp-1:devo/6M2YuzjOnn` |
| 組織DON | `don:identity:dvrv-jp-1:devo/6M2YuzjOnn` |
| GitHub | `konchangakita-app/devrev-testsite` |
| Vercel Project | `devrev-testsite` / `prj_KLo1g91l2NkD1u72cq287mEI38D1` |
| 本番入口 | https://devrev-testsite.vercel.app/support/ |
| 稼働デプロイ | `dpl_2U7FvGocguh5KBG2inC84EFPFxTv`、READY、production |
| 稼働コミット／GitHub main | `8c7ccbae4417e88a373ac71843d5ff6497b279a7` |
| 調査開始時のローカルHEAD | `de4bd1d6c913b3a7da9162104d444ccda8958561` |
| 未反映の実装・記録 | 上記ローカルHEADまで10コミット。今回の台帳更新はこの数に含まない |

VercelのプロジェクトID・稼働デプロイ・GitHub連携先をAPIで照合した。同名プロジェクトという推測だけでは判断していない。コードのプッシュ・新規デプロイは今回行っていない。

個人PATを社員の本番認証には採用しない。Dev認証方式と権限解除の反映時間の運用は後続検討とし、今回はRevの問い合わせ・回答ページの設定準備を先行する。社員Revアカウントの新設や内部記事のRev公開はこの台帳で承認・実施したものではない。

## 1. 業務・記事グループ

棚卸し時の既存26グループに、ユーザー許可後に下記5件を追加した。現在は31件。全5件をstatic／rev_userとして作成・読み返し確認済み。

| グループ名 | ID末尾 | 直接所属 | 使用先 |
| --- | --- | --- | --- |
| REV_EndUsers | group/24 | eu | PAGE_GROUPS.customer |
| REV_Partners | group/25 | si | PAGE_GROUPS.customer |
| REV_Operators | group/26 | op | PAGE_GROUPS.operator |
| REV_KB_A_Readers | group/27 | eu・si・op | ARTICLE_GROUPS.A、記事AのVisible to |
| REV_KB_B_Readers | group/28 | op | ARTICLE_GROUPS.B、記事BのVisible to |

完全なDONはJSONに登録済み。業務と記事の両グループへ本人を直接所属させ、全7件のmember_rev_orgを初期確認Workspaceに限定した。グループの入れ子は使っていない。

既存のCustomers、Verified Customers、Customer Admins、Group Aは業務グループへ自動採用していない。初期3ユーザーにCustomer Adminを付与していない。

## 2. ユーザー・支援先・委託範囲

ユーザー指定の+別名eu／si／opを、完全一致のメール検索後にRevとして新規作成した。Revは棚卸し時207件から210件になった。アドレス全文・氏名・パスワードは台帳へ転記していない。

| 指定別名 | 役割 | Rev ID末尾 | 初期Workspace | 記事 |
| --- | --- | --- | --- | --- |
| eu | エンドユーザー | revu/30u23epL | REV-1Fsq9ZcVN | A |
| si | 代理問い合わせSIer | revu/1BPGtGqs | REV-1Fsq9ZcVN | A |
| op | 委託オペレーター | revu/KUZP2fJ5 | REV-1Fsq9ZcVN | A・B |

既存の検証対象Workspace（親Account account/1Byv5fhJY）に関連付け、本人セッションと閲覧を確認した。初期OPの委託範囲案はこの1件だけで、他のWorkspaceは自動登録していない。

**サイト会員／SUPPORT_PRODUCTION_ACCOUNTSとの対応は未登録・未照合。** Productionの既存キーは保全対象。選択した設定値の取得応答にvalueが含まれず、その内容は確認できなかった。今回作成したのはDevRevのRevユーザーであり、サイトのログインアカウントではない。

参考として、従来テストRev revu/1EqomwJXyの既存4 Workspace・本人起票の顧客公開チケット25件はJSONに残した。この従来Revには今回の初期役割を付与せず、回答対象にも自動登録していない。

組織全体の29 Workspace・26 Accountは、既存のexternal_ref／external_refsからworkspace_session_contextを解決できた。参照文字列自体は記録しない。完全なID・親Account対応・準備状態はJSONを参照。SIerの追加支援先や本運用の委託先は、初期1件とは分けて確定する。

## 3. 記事A/B

既存記事の共有先を変更しない専用テスト記事の作成をユーザーが指定したため、下記2件を追加した。

| 区分 | 記事 | 本文 | 共有先 |
| --- | --- | --- | --- |
| A | ART-151（article/151） | artifact/1738、合成devrev/rt | REV_KB_A_Readersだけ、Viewer |
| B | ART-152（article/152） | artifact/1739、合成devrev/rt | REV_KB_B_Readersだけ、Viewer |

公開versionを固定しPublished、notify=false。ARTICLE_CATALOGはこの2件だけを選択済み。実APIでeu・siはAのみ、opはA/Bの本文表示と検索に成功し、eu・siのB記事／本文、3人の内部ART-148を拒否できた。[検証結果](support-kon-jp-initial-provisioning.md)を参照。

記事数は38件から40件になった。新規2件を含めてpublished/externalが26件、published/internalが11件、draft/externalが2件、archived/externalが1件。既存38件の公開状態・区分・共有先は不変と照合した。

既存の公開External24件は、移行・追加採用候補として保留する。14件には識別できるRevグループ共有があり、10件は今回の公開メタデータでRevグループを識別できず、6件にはmemberを識別できない共有要素があった。既存記事を今回のA/Bへ自動分類していない。ART-10等のPDFは現在の本文変換対象外。

本文取得ホストは既存記事と新規2件の本人取得で確認した。

`devrev-artifacts-prod-apnortheast1.s3-accelerate.dualstack.amazonaws.com`

内部記事は初回カタログから除外し、社員認証も後続検討のまま有効化しない。

## 4. 起票・回答の設定

| 項目 | 確認できた値／状態 | 本番への採用 |
| --- | --- | --- |
| 起票先Partの参考 | `don:core:dvrv-jp-1:devo/6M2YuzjOnn:capability/11` | 未確定 |
| 担当Devの参考 | `don:identity:dvrv-jp-1:devo/6M2YuzjOnn:devu/1`、active | 未確定 |
| 参考元 | 既存TKT-347のルーティングメタデータ | 本文は取得・転記対象外 |
| 新規起票資格情報 | SUPPORT_CUSTOMER_CREATE_TOKEN | Production未登録、専用サーバー資格情報が必要 |
| 起票／追加返信先 | CUSTOMER_WRITE_WORKSPACES | 未選択 |
| オペレーター委託先 | OPERATOR_WORKSPACE_ACCESS | 未選択 |
| 回答可能チケット | OPERATOR_REPLY_TICKETS | 未選択 |

Partはparts.listに存在し、Ownerはdev-users.listでactive・同一組織と照合した。既存TKT-347のReported byは上記テストRevではないので、本人チケットの正例やそのままの初期回答対象には使わない。Part／Ownerも、既存チケットで使われているだけで新規起票の既定値として承認されたとは扱わない。

今回、roles.listをtarget指定のみで再確認し、記事Viewerはrole/default132、チケットEditorはrole/default415とkon-jp上で照合できた。前回のprincipalを含む要求の400は解消。新A/B記事は確認したViewerを使用し、チケット共有はまだ変更していない。

初期の回答対象は、選んだチケットへのDevRev側の共有と、サイトの回答allowlistの両方を設定する。新しい起票が自動で回答対象に追加される実装ではない。初期運用では共有とallowlistの追加を管理側で行う。Reported by・Ownerをオペレーターへ変更してアクセスを付与しない。

## 5. 環境変数の追加差分案

下表のSUPPORT_接頭辞はすべて必要。JSONのproposed_settingsはSupportSettingsのフィールド名で保存している。値は将来の投入案であり、現時点では適用していない。

| 環境変数 | 台帳の初期値 | 有効化に必要な対応 |
| --- | --- | --- |
| SUPPORT_PAGE_SHELLS_ENABLED | false | グループ・会員対応後にtrue |
| SUPPORT_PAGE_GROUPS | customerにgroup/24・25、operatorにgroup/26の実DON | 登録案を照合済み、環境への反映は未実施 |
| SUPPORT_PAGE_SHELL_ACCESS | 空 | 個人指定への代替許可を使わない |
| SUPPORT_PAGE_WORKSPACES_ENABLED | false | 対象Workspace照合後にtrue |
| SUPPORT_CUSTOMER_TICKET_READS_ENABLED | false | 問い合わせ側の本人読み取り確認後にtrue |
| SUPPORT_OPERATOR_TICKET_READS_ENABLED | false | 委託範囲・共有確認後にtrue |
| SUPPORT_OPERATOR_WORKSPACE_ACCESS | 初期opのDON→REV-1Fsq9ZcVNの実DON | この1件のみ、サイト反映は未実施 |
| SUPPORT_CUSTOMER_CREATES_ENABLED | false | 起票先・Part・Owner・資格情報の確認後にtrue |
| SUPPORT_CUSTOMER_REPLIES_ENABLED | false | 対象Workspace・本人返信確認後にtrue |
| SUPPORT_CUSTOMER_WRITE_WORKSPACES | 空配列 | 承認済み起票／追加返信先DON |
| SUPPORT_CUSTOMER_CREATE_PART | 空 | 承認したPart DON |
| SUPPORT_CUSTOMER_CREATE_OWNER | 空 | 承認したactive Dev DON |
| SUPPORT_CUSTOMER_CREATE_TOKEN | JSONに値を置かない | 専用サーバー資格情報を秘密情報ストアに登録 |
| SUPPORT_OPERATOR_REPLIES_ENABLED | false | 本人名義の回答と再送確認後にtrue |
| SUPPORT_OPERATOR_REPLY_TICKETS | 空配列 | 共有済みの初期回答対象チケットDON |
| SUPPORT_ARTICLES_ENABLED | false | A/Bの公開先と本人取得確認後にtrue |
| SUPPORT_ARTICLE_CATALOG | article/151→A、article/152→Bの実DON | 本人取得確認済み、サイト反映は未実施 |
| SUPPORT_ARTICLE_GROUPS | Aにgroup/27、Bにgroup/28の実DON、internalは空 | 直接所属と公開先を照合済み |
| SUPPORT_ARTICLE_BODY_DOWNLOAD_HOSTS | 上記の確認済みホスト1件 | 本人での本文確認後に利用 |
| SUPPORT_ARTICLE_RESOURCE_HOSTS | 空配列 | 元記事リンクを許可する場合だけ別途指定 |
| SUPPORT_STAFF_ENABLED | false | 社員認証は後続検討 |
| SUPPORT_STAFF_TICKET_READS_ENABLED | false | 同上 |
| SUPPORT_STAFF_REPLIES_ENABLED | false | 同上 |
| SUPPORT_STAFF_WORKSPACE_ACCESS | 空 | 同上 |
| SUPPORT_STAFF_SELF_TOKENS | 空 | 個人PATは本番採用しない |

新ページ関連キーは調査時点でProductionに未登録。既存のSUPPORT_MODE、SUPPORT_PREVIEW_ACCOUNTS、SUPPORT_PRODUCTION_ACCOUNTS、SUPPORT_PRODUCTION_REV_AAT、SUPPORT_PORTAL_DIRECTORY_TOKEN、およびチャット・Webhook関連キーは登録済みで、保全対象。値を確認できたという意味ではない。

既存アカウント対応JSONの選択取得を試みたが応答にvalueが含まれず、mode・登録アカウントの内容は未照合。ローカル.envのSupportSettingsはdisabled・アカウント0件であり、本番値として採用しない。資格情報の主体・組織・期限についても、登録有無の確認と実利用可能性を区別している。

## 6. セルフチェック結果

- dev-orgs.getの組織DONとslugがkon-jpに一致。
- Vercelプロジェクト・本番エイリアスのデプロイ・GitHubリポジトリを照合。GitHub mainも別途ls-remoteで確認。
- グループ・記事IDの重複なし。台帳内の全DONがkon-jpで、テスト組織DONの混入なし。新5グループ・3ユーザー・7件の所属・2記事を別の読み取り処理で再確認。
- 全29 Workspaceで既存参照値から認証用contextを解決できた。
- 既存テストRevの本人起票・顧客公開・所属Workspaceの条件で25件を照合。
- 起票先の参考Partが存在し、参考Ownerがactive。
- proposed_settingsを既存のSupportSettingsモデルで検証でき、追加機能フラグはすべてfalse。
- 台帳にトークン・メール全文・パスワード・実顧客本文・署名URLを含めていない。初期記事は合成データのみ。

**初期のネイティブ設定とA/B実閲覧は確認済みだが、ready_for_activationはfalse。** サイト会員・ログイン設定、環境変数の反映、起票先と資格情報、チケット共有・回答対象が残っている。

アプリコードの変更はないため、今回は設定スキーマと実APIで作成後の状態・本人閲覧を確認した。前回のアプリ回帰テスト106件成功は維持するが、この台帳の確認を本番受け入れテストの完了とは扱わない。

## 7. 次の設定・公開順序

1. 初期eu／si／opのサイト会員とSUPPORT_PRODUCTION_ACCOUNTSの対応を整備し、既存ユーザーを保全する。
2. 台帳の実DONを追加環境設定へ反映する準備を行う。機能フラグはfalseを維持する。
3. 起票Part／Owner・専用書き込み資格情報・起票対象Workspace・初期回答チケットと共有を確定する。
4. 既存Rev AAT／ディレクトリ資格情報の主体・組織・期限を照合する。APIセルフチェックは既存サービス主体117の新しい短命AATを使ったもので、Production設定値の更新・照合完了とは区別する。
5. レビューしたコードをプッシュ・デプロイする。追加フラグはfalseのまま、既存supportとログインの回帰を確認する。
6. 問い合わせ・回答・記事の読み取りを限定対象で順に有効化し、実ログインと範囲外拒否を実画面で確認する。
7. 起票・追加返信・公開回答を順に有効化し、本人・対象・1件だけの保存を確認する。

切り戻しは新ページ・記事・各書き込みフラグをfalseへ戻す設定差分を用意し、デプロイ後の反映を確認する。既存アカウントや資格情報を空で上書きしない。Dev認証と解除反映時間の検討は、この設定準備と分けて継続する。
