# `/support/` のRevチケット閲覧 – 調査・検証引き継ぎ

最終更新は2026-12-10。トークン本体、Cookie、個人情報はこの文書やGitに保存しないでください。

## 本番実装と検証結果（2026-12-09）

[KONグループのサポートサイト](https://devrev-testsite.vercel.app/support/) に、コミット `e5992e6` をVercel本番へ反映した。会員はサポート画面のプルダウンで所属アカウントとワークスペースを確認し、KONサイト内でチケットの一覧・詳細を開ける。

### 実装方法

- KONグループ会員としてログインしたユーザーを、設定済みの `kon-jp` のRevユーザーに対応付ける。`SUPPORT_PORTAL_DIRECTORY_TOKEN` をサーバー側だけで使用し、`rev-users.associations.list`、`rev-orgs.get`、`rev-orgs.list` から所属先を解決する。ワークスペース名やチケットIDの個別登録は不要。 [所属の取得](../sites/support/portal.py)
- ワークスペースを選ぶと、`/support/tickets?workspace=<ID>` へ移動する。一覧と詳細のリクエストごとに本人の所属先を読み直し、指定IDが本人の選択肢にあることを確認する。所属を確認できないワークスペースは404になる。詳細から一覧に戻るリンクにも選択を引き継ぐ。 [画面ルート](../sites/support/main.py) · [選択フォーム](../sites/support/templates/workspace_picker.html)
- 選択時は、同じサーバー側の読み取り資格情報で `works.list`、`works.get`、`timeline-entries.list` を呼び出す。一覧と詳細の両方で `kon-jp` のチケットであること、選択したワークスペースと `rev_org.id` が一致すること、本人が `reported_by` に含まれること、`visibility.label` が明示的に `external` であることを照合する。表示するコメントは対象チケットの顧客公開分に限る。 [チケットの認可](../sites/support/tickets.py)
- ワークスペース指定がない場合は、AATから発行した有効期間5分のRev本人セッションで既定のワークスペースを読み取る。明示選択時の表示範囲は上記の条件で決まり、DevRev顧客ポータルの個別共有ルールとの完全な一致や、依頼者以外に共有されたチケットの表示は検証範囲外。 [本番設定](support.md#kon-jp-本番モード)

### Chromeでの本番検証

| 会員 | 操作 | 確認結果 |
| --- | --- | --- |
| `kon111` | `work1` を選択 | `TKT-328` が一覧に表示され、詳細を開けた。 |
| `kon111` | 一覧で `work3` に切り替え | `TKT-338` が一覧に表示され、詳細を開けた。詳細の一覧リンクにも `work3` が引き継がれた。 |
| `kon212` | ログインして選択肢とチケット一覧を確認 | `work3` は選択肢に出ず、`TKT-338` も一覧に出なかった。 |
| `kon212` | `TKT-338` の詳細URLを直接開く | ワークスペース指定あり・なしの両方でHTTP 404をChromeのNetworkで確認した。 |

上記のデプロイ・検証ではDevRevの設定や所属を変更していない。デプロイ前の自動テスト19件も通過した。

## 初期調査の記録（2026-12-07）

以下は当時の実装と調査計画。公開APIをRev本人セッションで呼び出したときの403など、当時の観測を記録している。

### 当初の目標と調査結果

- 独自サイトの `/support/` に、ログインしたRevユーザーが本人または正当に許可されたRevグループの顧客公開チケットを閲覧する**ページ内の独自UI**（一覧・詳細）を設置する。顧客ポータルへの遷移や浮動PLuGウィジェットの表示は同じ要件ではない。
- サイトのサーバーに適切に保管したAATは利用候補。個人PATを本番サイトに設定せず、AATやRevセッショントークンをブラウザへ配信しない。
- `kon-jp` で確認した範囲では、AATからRev本人のセッションは発行でき、返却トークンの主体は対象チケットの `reported_by` と一致したが、そのセッションによる公開 `works.list` / `works.get` はともに **403**。AAT単体でも対象チケットの取得は成功していない。したがって現在の実測をもって独自UIのチケット閲覧経路が成立したとは言えない。
- PLuGウィジェットにはTicketsタブがあり、顧客ポータルも標準の閲覧画面である。一方、調べた公開Web SDKメソッドに、独自UI用のチケット一覧・詳細をJavaScriptのデータとして返すheadless APIは見つからなかった。「PLuGはチャットのみ」でも、「Ticketsタブがあるから独自UIの取得APIもある」でもない。

### 当時のリポジトリの実装と限界

- [`sites/support/config.py`](../sites/support/config.py): `conversation-production` は閲覧専用で、チケット読み取りにレストラン用AATを選ぶ。AATはサーバー側の資格情報として扱う。
- [`sites/support/tickets.py`](../sites/support/tickets.py): Rev向け一覧は `works.list(type=ticket, reported_by=本人ID)`、詳細は `works.get`。取得後も `external` の可視性、`reported_by` の本人ID、設定された対象チケット（またはサイト作成物）を照合する。Revグループで共有されたチケットの一覧は**現状未実装**であり、グループ所属だけを閲覧許可とみなさない。Rev向けの詳細コメントは `external` に絞る。
- 同ファイルの `rev_session()` はAATとRevアカウントのテナント／主体を照合し、`auth-tokens.create` に `rev_info.user_ref` を渡して発行したRevトークンの主体を確認する。ただし現行の発行要求では `expires_in_mins` を明示していない。このRevトークンは会話・投稿用の経路で使われており、チケット読み取りが可能であることを意味しない。
- 同ファイルの `works.get` 上流403/404はサイト側で404に変換され、一覧ページングは最大5ページ×100件に制限される。表示漏れの切り分け時には、上流の状態とこの制限を別途確認する。
- [`tests/test_support.py`](../tests/test_support.py) は模擬HTTP通信による表示・認可分離などのテスト。実DevRevのRevセッショントークンで `works.list/get` が成功する証拠ではない。
- [`support.md`](support.md) には既存モードと `kon-testtest-111` での別の検証を記載。そこでいうローカル／プレビューの成功やサイト側の403（返信・CSRF）を、今回の `kon-jp` の公開 `works.list/get` の403と混同しない。

### 実測結果 – 資格情報と組織を分けて読む

過去の読み取り検証の記録。以下の200/403は**公開 `works.list/get` に対する当時の応答**であり、トークン値やリクエストの認証ヘッダーは記録しない。対象チケットは `kon-jp` の TKT-347（顧客公開、`reported_by` は検証対象のRevユーザー）。

| 組織・主体 | `works.list` | `works.get` | この結果が示すこと |
| --- | --- | --- | --- |
| `kon-testtest-111` のDevユーザーPAT | `reported_by` 絞り込みで200、12件 | TKT-114・TKT-113で200 | テスト組織でのDev主体の対照。AATの成功ではない。 |
| `kon-jp` のDevユーザーPAT | `reported_by` 絞り込みで200 | TKT-347で200 | 対象データが存在する対照。Revでの認可を証明しない。 |
| `kon-jp` の既存AAT | 無条件・`reported_by` 絞り込みとも200、0件 | TKT-347で403 | AAT所持だけでは対象の取得を確認できない。 |
| `kon-jp` の当該AATから発行したRev本人セッション | 403 | TKT-347で403 | 発行されたRevトークンの主体は `reported_by` と一致。それでもこの公開経路では拒否。 |

Rev本人の再試験では有効期間を5分に指定した。初回の期限指定なしのセッションは意図せず長期有効だったため、当該**セッションのみ**失効し、失効応答を確認した。AATを失効した事実はない。トークン値はこの文書には載せない。

公開 `works.list/get` の仕様にはチケット型の必要スコープとして `ticket:read` / `ticket:write` / `ticket:all` が記載されるが、それだけでRevセッションの当該エンドポイント利用や対象チケットのオブジェクト認可は保証されない。`auth-tokens.create` の `authz_scopes` はAAT/PAT向けの設定であり、Revセッションへ付与して403を解消する方法と決めつけない。

### 403の原因 – 未確定

ローカルで確認した `archon-policy` のRev-user endpoint allowlistは候補だが、対象リクエストの実ログ・稼働中のポリシー・Fastly側の判定を照合できていない。**Gatewayで拒否されたと断定しない**。`aat:act-as` の過去の403も別の要求・別の問題であり、今回の閲覧403と同一原因と仮定しない。

切り分け時は安全に取得できる相関ID／時刻／呼出経路、認証トークンの種別と主体（値は記録しない）、Fastly・Gateway・MFZ・下流の判定、実際の対象チケット可視性と共有設定を照合する。ログが取れなければ原因は未特定のまま残す。

### 当時のChrome DevTools調査計画

顧客ポータルに正当にアクセスできる検証Revユーザーを使い、Networkで一覧と詳細を開いたときの通信を調べる。**内部通信の発見は外部向けサポート対象APIの発見と同義ではない**。

1. 対象アカウント／グループに見えるチケットの一覧表示、詳細表示、ページング・検索時に、どの種類の要求が発生するかを確認する。エンドポイント名、メソッド、パラメータの名称、応答のフィールド構造を**秘匿値・本文を除いて**記録する。
2. 同一のチケットに対し、本人依頼者と正当に共有されたグループメンバーの表示差を確認する。アカウント／workspace／groupのスコープ、`shared_with` 等の共有条件、`visibility`、公開コメントと社内メモの分離を観察する。グループ所属だけを十分条件としない。
3. ポータルで使う認証方法と通信の提供範囲（公開APIか内部APIか）を、公式ドキュメント／担当チームに照合する。内部エンドポイントの直接呼出しやブラウザCookieの流用を本番の実装案に採用しない。
4. 403を再現・比較できるなら、機密情報を含まない相関ID、時刻、対象経路を記録してサーバー側の判定ログと突き合わせる。ブラウザのHAR、Authorizationヘッダー、Cookie、トークン本体、チケット本文はGitに置かない。

判断条件: 顧客ポータルが使う通信の把握だけでなく、**独自UIから正式に利用可能な認証・一覧／詳細API契約とオブジェクト認可**が確認できて初めて実装経路を確定する。契約が確認できない場合は、サーバー側の適切な資格情報で取得する正式な経路と、Rev本人／顧客組織／共有・グループ／公開範囲を二重に判定する方法を製品担当へ確認する。

### 参考資料

- [公開Web SDKメソッド](https://developer.devrev.ai/sdks/web/methods)・[Revユーザー識別](https://developer.devrev.ai/sdks/web/user-identity)・[ウィジェットのカスタマイズ](https://developer.devrev.ai/sdks/web/customize)。ウィジェットの機能と独自UIのデータAPIを分けて読む。
- [公開Works一覧](https://developer.devrev.ai/beta/api-reference/works/list)・[公開Works詳細](https://developer.devrev.ai/beta/api-reference/works/get)・[Auth Tokens Create](https://developer.devrev.ai/api-reference/auth-tokens/create)。仕様のスコープ表記と実際のRevセッション認可を分けて読む。
- ローカルの `archon-policy/policies/gateway.rego` と関連テスト。調査時点のコード上の候補であり、`kon-jp` の稼働判定の証拠ではない。
- DevRev社内資料「MFZ Playbook」「API Whitelist for AAT」「PLuG SDK TC」「l2-triager-ledger」。前二者は拒否層やAAT許可リストの調査導線、後二者はウィジェット／ポータルの挙動の参考であり、今回の外部公開APIでの成功証拠ではない。
