# kon-jp 初期Revグループ・メンバー・記事の設定結果

実施日: 2026-12-16（JST）。ユーザー指定に基づき、kon-jpに専用グループ5個、指定の+アドレスのRevユーザー3人、合成本文の専用A/B記事2件を作成した。**DevRev側の初期設定は適用済み。Webサイトの環境変数・アカウント登録・デプロイは未実施。**

台帳: [本番用設定一覧](support-kon-jp-production-settings.md)、[設定JSON](config/support-kon-jp-production.json)。

## グループと初期メンバー

Tenantは `dvrv-jp-1:devo/6M2YuzjOnn`。下表のgroup／revuはすべてこの組織のidentity DON。

| グループ | ID末尾 | 直接所属 |
| --- | --- | --- |
| REV_EndUsers | group/24 | eu |
| REV_Partners | group/25 | si |
| REV_Operators | group/26 | op |
| REV_KB_A_Readers | group/27 | eu・si・op |
| REV_KB_B_Readers | group/28 | op |

全5件がstatic／rev_userであることを、作成応答と別のgroups.getで確認した。作成直後は空だったことを確認し、その後に下記7件を直接所属させた。

| 指定の+別名 | 業務役割 | Rev ID末尾 | 使用するページ | 記事 |
| --- | --- | --- | --- | --- |
| eu | エンドユーザー | revu/30u23epL | customer | A |
| si | 代理問い合わせSIer | revu/1BPGtGqs | customer | A |
| op | 委託オペレーター | revu/KUZP2fJ5 | operator | A・B |

3アドレスは完全一致で既存Revを検索し、未登録だったため新規作成。異なる3つのIDであることを確認した。アドレス全文・トークン・パスワードは台帳へ保存しない。

初期確認の対象は、既存の `REV-1Fsq9ZcVN`（親Account `account/1Byv5fhJY`）に限定した。既存参照値を照合して3ユーザーを関連付け、各所属のmember_rev_orgも同じWorkspaceに一致することを確認した。他の所属先を自動で委託先へ追加していない。

Customer Adminsへ追加していない。5グループの所属が指定のIDだけであり、EU/SIがオペレーター／B閲覧者に混ざっていないことを再確認した。

## 専用記事

| 区分 | 記事 | 本文artifact | Visible to／共有先 |
| --- | --- | --- | --- |
| A | ART-151（article/151） | artifact/1738 | REV_KB_A_Readersだけ |
| B | ART-152（article/152） | artifact/1739 | REV_KB_B_Readersだけ |

本文は合成のdevrev/rt形式で、見出し・段落・箇条書きとA/B固有の検索用文字列を含めた。実顧客情報は含めていない。本文ファイルはDevRevが返したストレージに、API認証情報を引き継がないクライアントでアップロードした。署名URL・フォームの秘密値は保存していない。

記事はDraft・専用グループへのViewer共有で作成し、本文artifactと対象グループを確認した後、published_versionを明示してPublishedへ変更した。notifyはfalse。Customers／Verified Customers等の広い共有先は付けていない。

Viewerはkon-jpのroles.list（target=article）でrole/default132と確認。チケットのEditorもtarget=ticketでrole/default415と確認した。前回の400はprincipalを含めた要求で起きており、今回の対象指定のみの読み取りでは200となった。チケット共有の変更は行っていない。

既存38記事のstatus・scope・shared_withを作成前後に比較し、不変であることを確認した。記事の既存共有をA/B用に置き換えていない。作成した2記事と3ユーザー・5グループは、初期設定として残している。

## 本人権限でのセルフチェック

既存サービス主体svcacc/117について5分のAATを発行し、既存Account／Workspace参照と各本人の既存external_refから、5分のRev本人セッションを発行した。主体・組織・期限を照合。トークンは表示・保存していない。

| 実APIの確認 | eu | si | op |
| --- | --- | --- | --- |
| 業務グループによるページ区分 | customerのみ | customerのみ | operatorのみ |
| Aの記事取得 | 200 | 200 | 200 |
| Bの記事取得 | 403 | 403 | 200 |
| Bの本文artifact情報 | 403 | 403 | 本文表示で成功 |
| 内部ART-148の取得 | 403 | 403 | 403 |
| ArticleReaderの一覧 | Aのみ | Aのみ | A・B |
| 許可された本文の表示・固有語検索 | 成功 | 成功 | A/Bとも成功 |
| Bのサイト詳細／本文検索 | 404／0件 | 404／0件 | 成功 |

本文表示では、公開versionの実ファイルから見出しと箇条書きのHTMLが生成されることも確認した。表示用HTMLに署名URLやストレージURLは含まれなかった。管理資格情報の本文への代替取得はない。

ArticleReaderへの接続であり、本番Webサイトのログイン操作ではない。新3ユーザーの会員DB・SUPPORT_PRODUCTION_ACCOUNTSへの登録はまだ行っていない。EU/SIによる起票・OPの回答送信も今回の確認には含めない。

### 独立した最終照合

別の読み取り処理で、5グループの種別・正確な直接所属・member_rev_org、2記事の単一Viewer共有先・公開version・本文artifact、Customer Admin未付与を再確認した。最終件数はグループ31、Rev210、記事40。確認はすべて成功した。

## 台帳への反映と残件

設定JSONのPAGE_GROUPS、ARTICLE_GROUPS、ARTICLE_CATALOG、初期OPのWorkspace対応に実DONを反映した。全ての機能有効化フラグはfalseのまま。内部記事はカタログへ含めず、社員の個人PATも設定していない。

次は、eu／si／opのサイト会員・本番ログイン設定の対応付けと、追加環境設定の反映準備。起票用Part／Owner・専用書き込み資格情報・初期チケット共有／回答allowlistは別途確定する。Dev認証と解除反映時間の検討は、ユーザー指定どおり後続事項とする。

## 後続の本番サイト反映

この記録はネイティブ設定時点の結果。その後、3会員のサイト登録・本番設定・デプロイと実ログイン検証を完了した。[本番公開検証](support-kon-jp-production-validation.md)を参照。
