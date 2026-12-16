# kon-jp 本番用設定一覧

調査日: 2026-12-16（JST）。状態: **3会員を本番サイトへ登録し、問い合わせ／回答ページと記事A/Bをデプロイ済み。TKT-351に限りOPの公開回答とカスタマーの追加返信を双方向で検証済み。実ログインでの確認結果は[本番公開検証](support-kon-jp-production-validation.md)を参照。**

[機械照合用JSON](config/support-kon-jp-production.json)に、確認したID・候補・未設定項目と、初期設定案および今回の適用設定を保存した。[初期設定と実API検証結果](support-kon-jp-initial-provisioning.md)も参照。このJSONは台帳であり、アプリが自動で読む設定ファイルではない。proposed_settingsは記事・ページ閲覧のみ有効。既存の基本設定を含まないため、そのまま全環境設定として投入しない。既存のアカウント・資格情報を上書きする完全な環境設定ではない。

## 対象と反映状況

| 項目 | 確認値 |
| --- | --- |
| DevRev組織 | kon-jp |
| Tenant | `dvrv-jp-1:devo/6M2YuzjOnn` |
| 組織DON | `don:identity:dvrv-jp-1:devo/6M2YuzjOnn` |
| GitHub | `konchangakita-app/devrev-testsite` |
| Vercel Project | `devrev-testsite` / `prj_KLo1g91l2NkD1u72cq287mEI38D1` |
| 本番入口 | https://devrev-testsite.vercel.app/support/ |
| 稼働デプロイ | `dpl_J6MsoP4s2pZ2BxrkmVPekkTeXKmZ`、READY、production |
| 稼働コミット／GitHub main | `d0bcd62d84bd04e05ba48f1f0f6c33e71e34ce72` |
| 調査開始時のローカルHEAD | `de4bd1d6c913b3a7da9162104d444ccda8958561` |
| 反映した実装 | 最新コードをmainへプッシュし、Production設定を反映してデプロイ済み |

VercelのプロジェクトID・稼働デプロイ・GitHub連携先をAPIで照合した。同名プロジェクトという推測だけでは判断していない。コードをプッシュし、本番環境変数の登録後に再デプロイした。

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

**サイト会員3件とSUPPORT_PRODUCTION_PAGE_ACCOUNTSの対応を登録済み。** 既存のPREVIEW_ACCOUNTS／PRODUCTION_ACCOUNTSは機密値を読み戻せないため上書きせず、新しい追加会員設定を併用する。ユーザー名は指定の+メールアドレス。個別パスワードと招待URLはmacOSキーチェーンに保存し、台帳・Gitへ記録しない。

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
| 追加返信先 | CUSTOMER_WRITE_WORKSPACES | 初期Workspace 1件、TKT-351の許可リストも必須 |
| オペレーター委託先 | OPERATOR_WORKSPACE_ACCESS | 初期Workspace 1件を適用済み |
| 回答可能チケット | OPERATOR_REPLY_TICKETS | TKT-351だけ |

Partはparts.listに存在し、Ownerはdev-users.listでactive・同一組織と照合した。既存TKT-347のReported byは上記テストRevではないので、本人チケットの正例やそのままの初期回答対象には使わない。Part／Ownerも、既存チケットで使われているだけで新規起票の既定値として承認されたとは扱わない。

今回、roles.listをtarget指定のみで再確認し、記事Viewerはrole/default132、チケットEditorはrole/default415とkon-jp上で照合できた。前回のprincipalを含む要求の400は解消。新A/B記事は確認したViewerを使用し、チケット共有はTKT-351のOP本人をEditor、TKT-352/353をViewerとして確認済み。

初期の回答対象は、選んだチケットへのDevRev側の共有と、サイトの回答allowlistの両方を設定する。新しい起票が自動で回答対象に追加される実装ではない。初期運用では共有とallowlistの追加を管理側で行う。Reported by・Ownerをオペレーターへ変更してアクセスを付与しない。

## 5. 環境変数の適用状態

下表のSUPPORT_接頭辞はすべて必要。JSONのproposed_settingsはSupportSettingsのフィールド名で保存している。記事とページ閲覧の設定を適用済み。空の任意項目はコード既定値を利用し、未設定の起票資格情報などは後続で確定する。

| 環境変数 | 現在値 | 確認・残件 |
| --- | --- | --- |
| SUPPORT_PAGE_SHELLS_ENABLED | true | 実ログインで確認済み |
| SUPPORT_PAGE_GROUPS | customerにgroup/24・25、operatorにgroup/26の実DON | 本番適用済み |
| SUPPORT_PRODUCTION_PAGE_ACCOUNTS | eu／si／opのサイト会員3件 | 既存2設定を保全して併用 |
| SUPPORT_PAGE_SHELL_ACCESS | 空 | 個人指定への代替許可を使わない |
| SUPPORT_PAGE_WORKSPACES_ENABLED | true | 初期Workspaceを実サイトで確認済み |
| SUPPORT_CUSTOMER_TICKET_READS_ENABLED | true | 本人のデモチケットと公開返信を確認済み |
| SUPPORT_OPERATOR_TICKET_READS_ENABLED | true | 共有されたデモ3件だけを表示確認済み |
| SUPPORT_OPERATOR_WORKSPACE_ACCESS | 初期opのDON→REV-1Fsq9ZcVNの実DON | この1件のみ、本番適用済み |
| SUPPORT_CUSTOMER_CREATES_ENABLED | false | 起票先・Part・Owner・資格情報の確認後にtrue |
| SUPPORT_CUSTOMER_REPLIES_ENABLED | true | TKT-351への本人返信とOP表示を確認済み |
| SUPPORT_CUSTOMER_REPLY_TICKETS | ticket/351の完全DONだけ | 空配列なら全件拒否。他2件の送信も403 |
| SUPPORT_CUSTOMER_WRITE_WORKSPACES | 初期REV-1Fsq9ZcVNの完全DONだけ | 起票は無効、返信はチケット単位の許可も必須 |
| SUPPORT_CUSTOMER_CREATE_PART | 空 | 承認したPart DON |
| SUPPORT_CUSTOMER_CREATE_OWNER | 空 | 承認したactive Dev DON |
| SUPPORT_CUSTOMER_CREATE_TOKEN | JSONに値を置かない | 専用サーバー資格情報を秘密情報ストアに登録 |
| SUPPORT_OPERATOR_REPLIES_ENABLED | true | TKT-351で本人投稿・重複防止を確認済み |
| SUPPORT_OPERATOR_REPLY_TICKETS | ticket/351の完全DONだけ | 他2件の送信は403、Viewer共有を保全 |
| SUPPORT_ARTICLES_ENABLED | true | A/B本文・検索と範囲外拒否を実サイトで確認済み |
| SUPPORT_ARTICLE_CATALOG | article/151→A、article/152→Bの実DON | 本番の本人取得確認済み |
| SUPPORT_ARTICLE_GROUPS | Aにgroup/27、Bにgroup/28の実DON、internalは空 | 直接所属と公開先を照合済み |
| SUPPORT_ARTICLE_BODY_DOWNLOAD_HOSTS | 上記の確認済みホスト1件 | 本人での本文確認後に利用 |
| SUPPORT_ARTICLE_RESOURCE_HOSTS | 空配列 | 元記事リンクを許可する場合だけ別途指定 |
| SUPPORT_STAFF_ENABLED | false | 社員認証は後続検討 |
| SUPPORT_STAFF_TICKET_READS_ENABLED | false | 同上 |
| SUPPORT_STAFF_REPLIES_ENABLED | false | 同上 |
| SUPPORT_STAFF_WORKSPACE_ACCESS | 空 | 同上 |
| SUPPORT_STAFF_SELF_TOKENS | 空 | 個人PATは本番採用しない |

新ページ関連キーはProductionへ登録済み。ページ・Workspace・記事・本人／共有チケット読み取りを有効化済み。OP公開回答はTKT-351だけ。顧客追加返信はTKT-351だけを有効化。顧客起票と社員認証は無効のまま。既存のSUPPORT_MODE、SUPPORT_PREVIEW_ACCOUNTS、SUPPORT_PRODUCTION_ACCOUNTS、SUPPORT_PRODUCTION_REV_AAT、SUPPORT_PORTAL_DIRECTORY_TOKEN、およびチャット・Webhook関連キーは登録済みで、保全対象。値を確認できたという意味ではない。

既存アカウント対応JSONの選択取得を試みたが応答にvalueが含まれず、mode・登録アカウントの内容は未照合。ローカル.envのSupportSettingsはdisabled・アカウント0件であり、本番値として採用しない。資格情報の主体・組織・期限についても、登録有無の確認と実利用可能性を区別している。

## 残る作業

- 顧客チケットの作成先Part・Owner、書き込み資格情報、許可Workspaceの確定。
- 回答対象を増やす場合は、対象チケットの共有とサイトの許可リストを両方追加する。
- 顧客の新規起票を別途有効化して保存結果・範囲外拒否を確認。返信対象を増やす場合もチケット単位の許可リストを更新する。
- 社員認証方式と権限解除の反映時間は後続検討。

切り戻しはページ・記事の有効化フラグをfalseにして再デプロイする。従来デプロイIDは本番公開検証記録に保存。会員やDevRev設定を削除する必要はない。

TKT-351の回答保存と顧客側表示、重複防止、他チケットの拒否は[OP回答検証](support-kon-jp-operator-reply-validation.md)を参照。

カスタマーからの追加返信、OP側表示、重複防止・範囲外拒否は[カスタマー追加返信検証](support-kon-jp-customer-reply-validation.md)を参照。
