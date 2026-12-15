# 記事A・B・内部の閲覧制御

実装・検証日: 2026-12-16（JST）。本番のフラグ・記事公開設定・グループ・所属は変更していない。

## 実装

問い合わせ・回答ページの記事欄、各配下の記事一覧・検索・詳細を接続した。

| 利用者／ページ | 閲覧できる上限 |
| --- | --- |
| Rev・問い合わせページ | A |
| Rev・回答ページ | A・B |
| Dev・回答ページ | A・B・内部 |

上表だけでは許可しない。設定された記事閲覧グループへの直接所属と、本人のDevRev APIによる取得成功が両方必要。Devに内部記事を自動許可せず、internalに対応する社員閲覧グループも必須とする。

- `SUPPORT_ARTICLES_ENABLED` は既定false。
- `SUPPORT_ARTICLE_CATALOG` は記事DONから `A`／`B`／`internal` への明示対応。未登録記事は取得しない。最大50件。
- `SUPPORT_ARTICLE_GROUPS` は区分から直接所属を確認するグループDONへの対応。名称・タグ・コレクション名では許可しない。異なる組織のグループは除外する。
- `SUPPORT_ARTICLE_RESOURCE_HOSTS` は本人向けAPIが返した元記事URLのリンクを表示できるHTTPSホスト。既定空。

カタログとグループ対応はサイト側の追加制限であり、DevRevの公開先・コレクション・共有権限を変更しない。標準ポータルやDevRev APIの直接URLを含めたA/Bの境界は、DevRev側にも正しい公開先を設定する必要がある。

## 取得と表示

1. ページの業務グループ、本人のWorkspace所属／明示担当範囲を確認する。Rev回答側は委託Workspace、Devは明示した担当Workspaceの範囲に限定する。
2. ページ上限と記事閲覧グループ所属の積集合から対象区分を決める。権限外区分・未登録ID・別組織IDは、記事取得前に拒否する。
3. 管理側メタデータで記事ID、published、External／Internalを照合する。実データのラベルは先頭大文字なので大小文字を正規化する。
4. Revは既存Workspaceを指定した5分の本人セッションで `internal/articles.get`、Devは本人確認済みDevセッションで `articles.get` を呼ぶ。本人側の403／404は記事なしとして扱い、管理本文へフォールバックしない。
5. ID・タイトル・公開状態・区分を再照合し、本人応答のタイトル・description・文字列のextracted_contentだけを表示・検索する。本人応答でscope／statusが省略される場合でも、管理側のpublished・区分確認は必須。明示的な不一致は拒否する。

検索は許可された記事を本人権限で取得した後のテキストだけが対象。権限外記事のタイトルや本文を使って検索しない。検索語は120字まで。本文はHTMLとして実行せず、エスケープしたテキストとして表示する。

添付ファイルの列挙・ダウンロード、外部URLのサーバー側取得、画像の埋め込み、AI回答への文脈投入は追加していない。ネイティブ記事でもextracted_contentが文字列で返れば本文を表示する。本文が取得できず、許可された元URLもない形式は「本文表示は準備中」と表示する。すべてのリッチ本文・添付形式に対応した実装ではない。

元URLは明示ホストのHTTPS、標準ポート、userinfoなし、制御文字なしに限定し、noopener／noreferrerで開く。管理側のresourceや添付URLを代替表示しない。

記事API障害時は業務ページの記事欄だけを取得失敗表示にし、問い合わせ・回答のページ自体は維持する。記事一覧・詳細の直接取得は502。全応答は既存のno-storeを継続する。

## セルフチェック

`.venv/bin/python -m unittest discover -s tests -p 'test_support*.py' -q`

85件成功（既存72件＋記事13件）。

- 全KBグループとNative APIが許可する模擬条件でも、問い合わせ側はAのみ、Rev回答側はA/Bのみ。Revの内部記事は取得前に拒否。
- Dev内部記事は別のinternal閲覧グループが必要。Dev本人認証はこの区分テストでは模擬であり、実認証の成立確認とは区別する。
- 閲覧グループ解除・業務ページの役割解除・未ログイン・未登録ID・別組織・別Workspaceの拒否。
- Draft、区分の誤登録（AにInternal記事）、ID不一致、不正なNative応答の拒否。
- 本人の403時、管理側タイトル・概要・本文が一覧・検索・詳細に出ない。
- HTML／scriptのエスケープ、許可外URL・userinfo・非標準ポートの除外、添付URLの非表示。
- 本人応答のscope／status省略でも、管理メタデータがDraftになれば拒否。
- 記事APIの503でも、業務ページはチケットを表示でき、記事の部分取得結果は出さない。

ブラウザでも合成データで問い合わせ側Aのみ、回答側A/B、記事検索と本文詳細を確認した。390px幅で横スクロールはなく、Revに内部記事のテキストは表示されなかった。合成環境では全KBグループを許可しているため、サイト側の役割上限も独立して確認できた。

## 実APIで確認できた範囲

テスト組織kon-testtest-111の既存記事を読み取り確認した。確認時点の34件はpublished/Internal 11件、published/External 15件、draft/Internal 8件。本文・タイトル・リソースURLは記録や合成データへ転記していない。

既存の架空SIer `revu/w6zSiuHw` と顧客Aの既存Workspace `revo/gRP4wCAE` を指定した本人セッションで確認:

- 外部公開ART-38の `internal/articles.get` は403だった。したがって、このRevでのA/B閲覧の正例は未確認。外部公開というラベルだけでは閲覧を保証できない。
- 内部ART-39は管理側 `articles.get` で200、同じRev本人では403。内部記事の拒否を再確認した。

記事・グループ・公開先・共有・所属への書き込みはない。上記は既存記事と当該本人セッションの結果で、全Revが全外部記事を読めないという結論ではない。

## 実API追加確認（2026-12-16）

同じSIer本人・顧客A Workspaceで、既存のpublished/External 15件を比較した。

| DevRev側の既存共有先 | 件数 | 本人のinternal/articles.get |
| --- | --- | --- |
| Customersを含む | 8 | 全件200 |
| Devだけへの共有または共有先なし | 7 | 全件403 |

ART-38の共有先はAll Users（member_type=dev_user）で、Customersではなかった。ART-38のpublic articles.getも本人では403。したがって、先の403だけでRev向け取得経路の不成立とは判断しない。ART-39の内部記事は引き続き本人403だった。

公式資料も、External・PublishedだけでなくVisible toによる顧客グループ指定を説明している。

- [Customer portal roles, groups, and access control](https://support.devrev.ai/en-US/devrev/article/ksqU6FO0-customer-portal-roles-groups-and-access-control)
- [Articles - Knowledge Management in DevRev](https://support.devrev.ai/en-US/devrev/article/CsHTBzn7-articles-knowledge-management-in-devrev)

### サイトの記事処理への接続

実APIのArticleReaderを、次の**プロセス内だけの仮設定**で実行した。DevRevの記事・共有先・グループ所属は変更していない。

- ART-26をA、ART-19をB、ART-39をinternalとするテスト用カタログ。
- 全区分の追加閲覧グループを既存Customers（group/default1）とし、SIerの実所属をAPI確認。
- 同一SIer本人・Workspaceでcustomer/operatorそれぞれのArticleReaderを実行。

| 確認 | 結果 |
| --- | --- |
| customer一覧 | ART-26のみ |
| operator一覧 | ART-26・ART-19 |
| 両ページのA詳細・タイトル検索 | 成功 |
| customerのB直接詳細 | 404 |
| 両ページの内部記事直接詳細 | 404 |
| 内部記事を本人APIで直接取得 | 403 |

これは実APIでの取得正例とサイト側の区分上限の確認。SIerに回答ページの業務権限を与えたものではなく、ルートのログイン・担当Workspace許可は今回の直接クラス呼び出しの検証範囲に含めない。ART-19は元々Customers向けなので、DevRev側でのB専用公開・非オペレーター拒否の正例には数えない。

### 本文形式の制約

取得に成功した8件のextracted_contentは文字列ではなく配列だった。ART-26で配列の要素はファイル名・種類・サイズ・ID・original_url・preview_url等の添付メタデータだった。本文文字列の配列と解釈して連結しない。

現在のArticleReaderは添付を取得しないため、確認したA/Bのbodyは空文字列。タイトル・概要による一覧・検索・詳細の取得正例であり、本文表示の受け入れ完了ではない。添付URLは出力・転記・取得していない。

### 次の専用フィクスチャ検証

テスト組織だけに、合成本文のA/B記事各1件とRev用閲覧グループ2個を用意する案。既存記事・本番kon-jpには触れない。

1. A閲覧グループに架空SIerと架空オペレーター、B閲覧グループに架空オペレーターのみを所属させる。
2. A/Bの記事をそれぞれのグループだけへ公開し、両本人セッションで直接APIとArticleReaderの一覧・検索・詳細を確認する。
3. B所属または公開先を解除し、同じセッションで再取得が拒否されることを確認する。
4. 一時所属・共有を解除し、検証記事を非公開にして後片付けの状態を確認する。

この段階では専用フィクスチャは未作成。グループ3・4はいずれも空で、既存のB専用共有記事は今回のpublished/External一覧にはなかった。外部書き込みは行っていない。

## 公開前の残件

- kon-jpのカタログ・A/B/社員閲覧グループDONとDevRev側の公開先を確定する。
- 専用A/B記事でDevRev側のB公開先による非オペレーター拒否と、公開先・所属解除後の失効を確認する。既存Customers記事の本人取得とサイト側区分上限の正例は上記で確認済み。Rev向け記事取得の正式なAPI契約も確認する。
- Dev内部記事の実API正例は、[Dev本人認証の課題](support-staff-validation.md)を解消してから検証する。
- リッチ本文・添付ファイル・直接の元URLは、対応形式と元システムの認可を別途確認する。AI検索への権限適用は未実装。

全機能を実環境で受け入れ確認済みとは扱わない。記事・Devの本番有効化は行っていない。
