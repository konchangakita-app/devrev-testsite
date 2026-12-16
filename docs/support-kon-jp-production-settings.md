# kon-jp 本番用設定一覧

調査日: 2026-12-16（JST）。状態: **設定台帳・追加差分案を作成済み。未適用・未デプロイ。**

[機械照合用JSON](config/support-kon-jp-production.json)に、確認したID・候補・未設定項目と、全機能無効の追加設定案を保存した。このJSONは台帳であり、アプリが自動で読む設定ファイルではない。proposed_settingsだけでも、そのまま本番へ一括投入しない。既存のアカウント・資格情報を上書きする完全な環境設定ではない。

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

既存26グループを全ページ取得し、直接所属も確認した。計画した下記5グループは、同名のものが存在しない。IDを推測して設定せず、新規作成後の実DONを登録する。

| 作成予定名 | 種別 | 直接所属させる対象 | 使用先 | 現状 |
| --- | --- | --- | --- | --- |
| REV_EndUsers | static / rev_user | エンドユーザー | PAGE_GROUPS.customer | 未作成 |
| REV_Partners | static / rev_user | 代理問い合わせを行うSIer | PAGE_GROUPS.customer | 未作成 |
| REV_Operators | static / rev_user | 委託回答者 | PAGE_GROUPS.operator | 未作成 |
| REV_KB_A_Readers | static / rev_user | 上記3役割の対象者 | ARTICLE_GROUPS.A、記事AのVisible to | 未作成 |
| REV_KB_B_Readers | static / rev_user | 委託回答者 | ARTICLE_GROUPS.B、記事BのVisible to | 未作成 |

業務グループと記事閲覧グループには、それぞれ本人を直接所属させる。入れ子の継承を前提にしない。Revの所属追加ではmember_rev_orgを明示し、対象Workspaceとの対応を確認する。

既存のCustomers（group/default1、207人）、Verified Customers（group/default10、113人）、Customer Admins（group/default7、3人）は、新ページの業務グループに自動採用しない。既存Group A（group/5、8人）も、名称だけで記事A用と判断しない。全員へのページ許可、SIerへのCustomer Admin付与は行わない。

## 2. ユーザー・支援先・委託範囲

既存Revは207件、Devは13件。既存の検証用メールアドレスに完全一致するRevを1件解決し、次のIDと所属を確認した。メール・氏名・パスワードは台帳へ転記していない。

- 既存テストRev: `don:identity:dvrv-jp-1:devo/6M2YuzjOnn:revu/1EqomwJXy`
- 本番での業務役割: **未指定**。エンドユーザー・SIer・オペレーターのいずれにも今回自動割り当てしていない。
- サイト会員／SUPPORT_PRODUCTION_ACCOUNTSとの対応: **未照合**。Productionのキー登録は確認できたが、選択した設定値の取得応答にvalueが含まれず、内容を確認できなかった。会員DBも今回照合していない。

| 所属Workspace | Account末尾 | 本人起票の顧客公開チケット | セッション参照値 |
| --- | --- | --- | --- |
| REV-1Fsq9ZcVN | account/1Byv5fhJY | 8件 | 確認済み |
| REV-1FQFk5l7S | account/1Byv5fhJY | 15件 | 確認済み |
| REV-zk6GWFax | account/1Byv5fhJY | 1件 | 確認済み |
| REV-LGnVSX69 | account/Zjcd05jR | 1件 | 確認済み |

完全なDONと本人起票チケット25件のIDはJSONに記載。これらは存在・所属の確認であり、支援契約や委託回答権限の承認ではない。オペレーターの回答対象には未登録。

組織全体の29 Workspace・26 Accountについて、既存のworkspace.external_refとaccount.external_refsからworkspace_session_contextを解決できた。参照値の文字列自体は記録しない。全29件のID・親Account対応・準備状態はJSONに記載した。

次に確定する対応は、各利用者のサイト会員とRev DON、エンドユーザー／SIer／オペレーターの役割、SIerの支援先Workspace、オペレーターの委託Workspace。オペレーターの候補は本人の既存所属とOPERATOR_WORKSPACE_ACCESSの積集合とし、全所属先を自動で委託範囲にしない。

## 3. 記事A/B

記事38件のID・公開状態・区分・共有先・本文形式を読み取り、区分ラベルの大小文字を正規化した。

| 状態／区分 | 件数 | 初回の扱い |
| --- | --- | --- |
| published / external | 24 | A/B分類の候補。まだカタログ登録しない |
| published / internal | 11 | Rev向けカタログから除外 |
| draft / external | 2 | 除外 |
| archived / external | 1 | 除外 |

公開Externalの24件はJSONに全IDを記載した。14件は識別できるRevグループ共有あり、10件は今回の公開メタデータではRevグループ共有を識別できなかった。後者をRevから必ず取得不能とは判断しない。6件にはmemberを識別できない共有要素があり、採用する場合は本人APIと共有設定の追加照合が必要。

| 既存の公開先 | 記事例 | 判断 |
| --- | --- | --- |
| Customersを含む | ART-150、ART-13、ART-11、ART-9、ART-1 | 既存の広い公開先。業務上の記事Aへの分類は未確定 |
| Verified Customersを含む | ART-38 | 同上 |
| Group A（group/5） | ART-144 | グループ名と今回の記事Aは同一視しない |
| その他の既存Revグループ | ART-64、63、62、61、60、59、10 | 既存用途を確認してから分類 |

A/Bの分類と採用記事IDが確定してから、ARTICLE_CATALOGとARTICLE_GROUPSを埋める。Bの記事には広いCustomers／Verified Customers等への共有を残さず、B閲覧グループを指定する。既存の標準ポータルにも関係するため、既存共有への変更差分を確認する。

本文取得ホストは、ART-144の許可された管理メタデータから次を確認した。

`devrev-artifacts-prod-apnortheast1.s3-accelerate.dualstack.amazonaws.com`

published_versionも存在した。今回は本文をダウンロードしておらず、kon-jpの新しいA/B公開先を使ったRev本人取得の確認ではない。本文形式は初回に対応済みのdevrev/rt・text/plain等を選ぶ。例としてART-10はPDFのため、現在の本文変換には対応しない。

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

記事共有の既存データにはrole/default132がある。記事・チケットの共有ロールをroles.listで追加確認した要求は400となったため、Viewer／Editorの本番用ロール名・ID対応は未確定として記録した。ロールIDをテスト組織からコピーしない。チケット共有の作成時に対象組織のロールを確認する。

初期の回答対象は、選んだチケットへのDevRev側の共有と、サイトの回答allowlistの両方を設定する。新しい起票が自動で回答対象に追加される実装ではない。初期運用では共有とallowlistの追加を管理側で行う。Reported by・Ownerをオペレーターへ変更してアクセスを付与しない。

## 5. 環境変数の追加差分案

下表のSUPPORT_接頭辞はすべて必要。JSONのproposed_settingsはSupportSettingsのフィールド名で保存している。値は将来の投入案であり、現時点では適用していない。

| 環境変数 | 台帳の初期値 | 有効化に必要な対応 |
| --- | --- | --- |
| SUPPORT_PAGE_SHELLS_ENABLED | false | グループ・会員対応後にtrue |
| SUPPORT_PAGE_GROUPS | customer/operatorとも空配列 | 作成した業務グループDONを登録 |
| SUPPORT_PAGE_SHELL_ACCESS | 空 | 個人指定への代替許可を使わない |
| SUPPORT_PAGE_WORKSPACES_ENABLED | false | 対象Workspace照合後にtrue |
| SUPPORT_CUSTOMER_TICKET_READS_ENABLED | false | 問い合わせ側の本人読み取り確認後にtrue |
| SUPPORT_OPERATOR_TICKET_READS_ENABLED | false | 委託範囲・共有確認後にtrue |
| SUPPORT_OPERATOR_WORKSPACE_ACCESS | 空 | 本人Rev DON→承認済みWorkspace DON配列 |
| SUPPORT_CUSTOMER_CREATES_ENABLED | false | 起票先・Part・Owner・資格情報の確認後にtrue |
| SUPPORT_CUSTOMER_REPLIES_ENABLED | false | 対象Workspace・本人返信確認後にtrue |
| SUPPORT_CUSTOMER_WRITE_WORKSPACES | 空配列 | 承認済み起票／追加返信先DON |
| SUPPORT_CUSTOMER_CREATE_PART | 空 | 承認したPart DON |
| SUPPORT_CUSTOMER_CREATE_OWNER | 空 | 承認したactive Dev DON |
| SUPPORT_CUSTOMER_CREATE_TOKEN | JSONに値を置かない | 専用サーバー資格情報を秘密情報ストアに登録 |
| SUPPORT_OPERATOR_REPLIES_ENABLED | false | 本人名義の回答と再送確認後にtrue |
| SUPPORT_OPERATOR_REPLY_TICKETS | 空配列 | 共有済みの初期回答対象チケットDON |
| SUPPORT_ARTICLES_ENABLED | false | A/Bの公開先と本人取得確認後にtrue |
| SUPPORT_ARTICLE_CATALOG | 空 | 承認した記事DON→A/B |
| SUPPORT_ARTICLE_GROUPS | A/B/internalとも空配列 | A/Bの閲覧グループDON、internalは初回空 |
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
- グループ・記事IDの重複なし。台帳内の全DONがkon-jpで、テスト組織DONの混入なし。
- 全29 Workspaceで既存参照値から認証用contextを解決できた。
- 既存テストRevの本人起票・顧客公開・所属Workspaceの条件で25件を照合。
- 起票先の参考Partが存在し、参考Ownerがactive。
- proposed_settingsを既存のSupportSettingsモデルで検証でき、追加機能フラグはすべてfalse。
- 台帳にトークン・メール・パスワード・本文・署名URLを含めていない。

**構造・存在確認は完了したが、ready_for_activationはfalse。** 未作成のグループ、役割・会員対応、支援／委託範囲、記事A/Bの分類、起票先と資格情報、回答対象が残っている。

アプリコードの変更はないため、今回は設定スキーマと実APIの読み取り照合で確認した。前回のアプリ回帰テスト106件成功は維持するが、この台帳の確認を本番受け入れテストの完了とは扱わない。

## 7. 次の設定・公開順序

1. 本番のエンドユーザー／SIer／Revオペレーターの役割、サイト会員対応、支援先・委託先を台帳へ埋める。
2. 専用Revグループ5個を作成し、実DONと直接所属を確認する。
3. 初期A/B記事・Part／Owner・起票先・回答対象を確定し、記事公開先とチケット共有の変更差分を用意する。
4. 秘密情報ストアへ起票用資格情報を用意し、既存Rev AAT／ディレクトリ資格情報の主体・組織・期限を照合する。
5. レビューしたコードをプッシュ・デプロイする。追加フラグはfalseのまま、既存supportとログインの回帰を確認する。
6. 限定対象で問い合わせ・回答・記事の読み取りを順に有効化し、範囲外の拒否を実画面で確認する。
7. 起票・追加返信・公開回答を順に有効化し、本人・対象・1件だけの保存を確認する。

切り戻しは新ページ・記事・各書き込みフラグをfalseへ戻す設定差分を用意し、デプロイ後の反映を確認する。既存アカウントや資格情報を空で上書きしない。Dev認証と解除反映時間の検討は、この設定準備と分けて継続する。
