# 独自サポートサイト

既存の FastAPI に `/support/` をマウントしています。ローカルデモでは、ログイン直後の画面で会話を開始し、「チケット」から一覧、詳細と返信に進めます。

[調査・検証引き継ぎ](support-rev-ticket-access-investigation.md) に公開 API の検証結果を記録しています。Rev 本人セッションを使った内部 API の実装と検証は、下の「kon-jp 本番モード」を参照してください。

## ローカル起動

### 問い合わせ・回答ページの枠組み

`/support/customer/` と `/support/operator/` に画面の枠組みを追加した。既定ではチケット・記事は未接続で、入力・送信も無効。別設定で業務グループ認可、Rev本人の企業・Workspace選択、問い合わせ側の一覧・詳細・公開返信の読み取りを有効にできる。

既存supportの起動設定とログインに加え、`SUPPORT_PAGE_SHELLS_ENABLED=true` で表示を有効にする。既定は無効で、無効時は両ページとも404、入口も表示しない。デモではRevに問い合わせページ、Devに回答ページを表示する。

グループ設定がない枠組み確認用の非デモ環境では `SUPPORT_PAGE_SHELL_ACCESS` のサーバー専用JSONに、DevRevユーザーDONごとの `customer`／`operator` を指定する。未登録の利用者には表示しない。デモでもこの指定を優先できるため、次の設定でcustomer-aから両方を確認できる。

```bash
export SUPPORT_PAGE_SHELLS_ENABLED=true
export SUPPORT_PAGE_SHELL_ACCESS='{"demo-rev-a":["customer","operator"]}'
```

有効化後は既存のサポートトップに利用可能なページへのリンクが出る。この設定は枠組みの表示許可だけであり、DevRevの業務グループ・チケット共有・記事権限を付与しない。問い合わせデータの読み取りには後述の業務グループ認可を必須にする。既存本番のRev専用ログイン条件やチケット閲覧専用モードは変更していない。

### 既存のローカルデモ

リポジトリのルートで実行します。既存サイトが使う接続先を上書きし、一時ディレクトリの SQLite を使います。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export SUPPORT_DEMO_DIR="$(mktemp -d)"
export DATABASE_URL="sqlite:///${SUPPORT_DEMO_DIR}/support.db"
export DEMO_GATE_ENABLED=false SUPPORT_MODE=demo
python -m sites.support.setup demo
uvicorn app.main:app --host 127.0.0.1 --port 5020
```

[サポートページ](http://127.0.0.1:5020/support/) のデモ用パスワードは各ユーザー共通の `support-demo-2026` です。普通に送信すると処理中からテスト応答に切り替わり、`失敗テスト` と送ると失敗表示になります。

| ユーザー名 | 役割 | 閲覧できるデモチケット |
|---|---|---|
| `customer-a` | Rev | DEMO-101 |
| `customer-b` | Rev | DEMO-102、DEMO-104 |
| `staff-a` | Dev | DEMO-101、DEMO-103、DEMO-104 |
| `staff-b` | Dev | DEMO-102、DEMO-103、DEMO-104 |

ヘッダーの立場はページ名ではなく本人の業務グループを表示する。本番では `SUPPORT_PAGE_GROUPS` に設定されたグループへの直接所属を確認し、`REV_EndUsers` は「エンドユーザー」、`REV_Partners` は「代理問い合わせ担当」、`REV_Operators` とDev本人は「サポート担当」とする。複数所属は併記し、取得失敗・該当なしは「立場未確認」とする。これは表示専用で、ページ・データの認可条件を変更しない。`groups.members.list` に加えて `groups.get` の読み取りを使用する。

ローカルデモでは `customer-a` がエンドユーザー、`customer-b` が代理問い合わせ担当、`staff-a` / `staff-b` がサポート担当。長いメールアドレスの確認用として `long.email.address.for.production.header.verification+customer@example.com`、`+partner@example.com`、`+operator@example.com` も同じパスワードで利用できる。オペレーター確認用のページは `SUPPORT_PAGE_SHELL_ACCESS='{"demo-rev-op":["operator"]}'` と `SUPPORT_PAGE_SHELLS_ENABLED=true` を設定して有効化する。ローカルの立場は検証用IDに定義されており、メールアドレス文字列から推測しない。

```bash
python -m unittest discover -s tests -p 'test_support.py' -v
```

テストは独自の一時 DB を使用し、DevRev への HTTP はテスト用に差し替えます。

## DevRev テスト組織のチケットをローカルで検証

`SUPPORT_MODE=ticket-local` と、下表の `SUPPORT_PREVIEW_ACCOUNTS`、`SUPPORT_PREVIEW_SESSION_KEY`、`SUPPORT_TICKET_TOKEN`、`SUPPORT_TICKET_FIXTURES` を環境変数に設定します。Rev アカウントに依頼者の DevRev ユーザー DON を設定し、`conversation_id` は省略します。対象はテスト組織の検証チケットに絞ります。秘密値はサーバー側の環境に置いてください。

```bash
python -m uvicorn sites.support.main:preview_app --host 127.0.0.1 --port 5021 --no-proxy-headers
```

ログイン後にチケット一覧を開きます。このモードでは DevRev から顧客公開のチケットと返信を読み取ります。会話の投稿経路は無効です。返信は既定で無効です。

返信も検証する場合は、直接担当する Dev アカウントを追加し、`SUPPORT_LOCAL_TICKET_REPLIES=true` と下表の返信用設定を指定します。投稿できるのは、読み取り対象でもあり、専用チケットの DON と検証用外部参照の両方が一致する顧客公開チケットに限ります。Rev アカウントは顧客公開の返信を閲覧できます。`SUPPORT_LOCAL_REV_REPLIES=true` を併用する場合は、同じ専用チケットの依頼者本人にも返信を許可します。Rev からの返信は担当 Dev の画面で「依頼者（Rev）」と表示します。既定の代理投稿では DevRev の投稿者はサーバートークンのユーザーで、本文にサイト経由と明記します。`SUPPORT_LOCAL_REV_AAT` と依頼者の `rev_user_ref` を設定した場合は、DevRev が返したセッションの本人 ID を照合し、そのセッションで投稿します。認証や本人確認に失敗した場合は代理投稿に切り替えません。

## 環境変数

| 変数 | 用途 |
|---|---|
| `SUPPORT_MODE` | 既定は `disabled`。`ticket-local` はローカル専用のチケット検証モード。`conversation-preview` は Vercel Preview でサポート画面だけを起動し、履歴を DevRev Conversation に保存する。`demo` は Vercel 外の SQLite 専用。`agent-preview` は PostgreSQL 専用で、Vercel の Production では無効 |
| `DATABASE_URL` | ローカルの専用 SQLite、または接続確認用 PostgreSQL |
| `SUPPORT_PREVIEW_ACCOUNTS` | `conversation-preview` または `ticket-local` のサーバー専用 JSON 配列。各アカウントに `id`（32桁小文字16進数）、`username`、`password_hash`（Werkzeug PBKDF2-SHA256）、`role`、`devrev_user_id`、`conversation_id` を設定 |
| `SUPPORT_PREVIEW_SESSION_KEY` | プレビュー専用の32文字以上のランダムなセッション署名鍵 |
| `SUPPORT_CONVERSATION_TOKEN` | テスト Conversation のタイムラインを読み書きできるサーバー専用トークン |
| `SUPPORT_TICKET_TOKEN`、`SUPPORT_TICKET_FIXTURES` | 任意。検証組織のチケット読み取り用トークンと、`TKT-12=don:…:ticket/12` 形式の対象一覧（複数はカンマ区切り） |
| `SUPPORT_LOCAL_TICKET_REPLIES` | 既定は `false`。ローカルで専用チケットへの返信を検証するときだけ `true` に設定 |
| `SUPPORT_LOCAL_REV_REPLIES` | 既定は `false`。ローカルの専用チケットで依頼者本人の返信も試す場合に設定 |
| `SUPPORT_LOCAL_REV_AAT` | 任意。Rev 本人としての投稿を検証する際の、同じテスト組織のサーバー専用アプリ認証トークン |
| `SUPPORT_PREVIEW_REV_AAT` | 任意。`conversation-preview` の Vercel Preview で、専用チケットの依頼者本人からの返信を検証するための、同じテスト組織のサーバー専用アプリ認証トークン。依頼者アカウントの `rev_user_ref` と返信用設定も必要です。認証・本人確認に失敗した場合は投稿を中止します |
| `SUPPORT_PREVIEW_TICKET_NOTES` | 既定は `false`。Vercel Preview で専用チケットの直接担当 Dev に社内メモの追加を許可する場合に `true`。返信用設定を併用し、DevRev には `visibility: internal` で保存します |
| `SUPPORT_TICKET_REPLY_FIXTURE`、`SUPPORT_TICKET_REPLY_TOKEN` | 任意。実返信を試す専用チケット DON（読み取り対象にも指定）と、返信用のサーバー専用トークン |
| `SUPPORT_AGENT_ROUTE` | `beta`（既定）は API リファレンスの経路。`internal` はガイドに記載の経路 |
| `SUPPORT_AGENT_ID`、`SUPPORT_AGENT_TOKEN` | 検証用 CX エージェントの ID とサーバー専用トークン |
| `SUPPORT_WEBHOOK_ID`、`SUPPORT_WEBHOOK_SECRET` | 対象 Webhook の ID と、DevRev が返した Base64 形式の HMAC 署名鍵 |
| `SUPPORT_WEBHOOK_VERIFY_KEY` | 初回登録の間だけ、DevRev に登録する `x-api-key` の共有値。署名鍵を設定した後は署名を使用 |

チケット本体は DevRev から取得し、別の DB へコピーしません。`agent-preview` はログインと会話履歴に PostgreSQL を使います。`conversation-preview` はアカウント対応を環境変数に置き、質問と返答を事前に作成した専用のテスト Conversation の非公開タイムラインに保存します。DevRev のエージェント文脈は `session_object` で維持されます。

`conversation-preview` はプレビュー専用の環境変数から署名鍵を導出します。他のモードは既存の DB 管理の共通鍵から導出します。プレビューでは Secure Cookie を設定するため、HTTPS が必要です。

## kon-jp 本番モード

Vercel の Production に限り、`SUPPORT_MODE=conversation-production` で有効になります。対象の会員を登録し、既存のデモ招待ゲートを通ってからサポートのログインフォームを使います。

- `SUPPORT_PREVIEW_ACCOUNTS` に認可する会員の `id`、`username`、`role=rev`、kon-jp の `devrev_user_id` と閲覧対象の `conversation_id` を設定します。パスワード照合と既存メール参照はレストラン会員DBを使います。
- 既存の機密変数を読み戻せない場合は、同じ形式の `SUPPORT_PRODUCTION_ACCOUNTS` に新規の本番会員を登録できます。両方の設定を合わせて使います。会員ID、ユーザー名、Rev ID、会話IDの重複は許可されません。
- `SUPPORT_PRODUCTION_PAGE_ACCOUNTS` は、新しい問い合わせ／回答ページの追加会員用です。既存の2設定を読み戻せない場合も保全して併用できます。3設定を横断して会員ID・ユーザー名・Rev ID・会話IDの重複を拒否します。
- サーバー側で有効期間 5 分の Rev 本人セッションを発行します。`SUPPORT_PRODUCTION_REV_AAT` にサポート用 AAT を設定できます。未設定時はレストラン AAT を使用します。チケット一覧は `/internal/works.list` で本人が依頼者の顧客公開チケットを全ページ取得します。チケット ID ごとの設定は不要です。
- 詳細も同じ認証方式で `/internal/works.get` を呼び出し、対象の ID、組織、チケット種別、依頼者を照合します。別会員のチケットや社内チケットには 404 を返します。コメントは顧客公開分だけを表示します。
- `SUPPORT_PORTAL_DIRECTORY_TOKEN` に、kon-jp の `rev-users.associations.list`、`rev-orgs.get`、`rev-orgs.list` を読み取れる資格情報をサーバー側で設定すると、`/support/` に本人の所属アカウント・ワークスペースが表示されます。候補の手動登録は不要です。トークン未設定や取得失敗の場合は、DevRev顧客ポータルのトップへのリンクを表示します。
- 明示的にワークスペースを選んだ場合は、同じ資格情報で `works.list`、`works.get`、`timeline-entries.list` を読み取ります。一覧・詳細ともにサイト側で本人の所属と、対象ワークスペース、依頼者、顧客公開区分を照合します。返信は対象チケットの顧客公開コメントのみ表示します。
- 本番の初回公開は閲覧専用です。会話作成・チャット送信・チケットへの書き込みは無効です。

## Rev認証用AATのローテーション

対象はテスト組織 `kon-testtest-111` の `conversation-preview` 構成です。サーバーはAATを使ってRev本人の短命なセッショントークンを取得します。サポート画面のログインCookieとは別に管理するため、AATの切り替えに伴う再ログインは不要です。

1. 旧AATが有効な間に、既存サービスアカウントの**完全なDON**を `client_id` に指定し、`auth-tokens.create` で通常AAT（`urn:devrev:params:oauth:token-type:aat`）を発行します。発行者は対象サービスアカウントの作成者、または同じDev組織の `Admins` メンバーです。確認したSTSでは、対象は同じ組織の実在する非既定サービスアカウントである必要があります。 [発行API](https://developer.devrev.ai/api-reference/auth-tokens/create) · [STSの認可と主体選択](https://github.com/devrev/sts/blob/1e575393db5f276928af773e2dec92abf177ee1f/internal/service/aat.go#L300-L355)
2. サーバー側で新旧JWTの `sub` を完全一致で照合し、後継の `exp` が旧AATより後であることを確かめます。両方が有効な間に後継AATでテスト用Revのセッショントークンを取得し、本人のIDと照合します。 `client_id` や管理APIの `subject` も調査に使えますが、同一主体の判定にはJWTの `sub` を使います。トークン本体はサーバー側のシークレットに保管します。
3. 旧AATを `SUPPORT_PREVIEW_REV_AAT`、後継AATを `SUPPORT_PREVIEW_REV_NEXT_AAT` に設定します。 `SUPPORT_REV_AAT_SWITCH_BEFORE_SECONDS` の既定値は60秒です。サーバーはRev認証の要求ごとに、旧AATが切り替え時刻に達し、後継AATが同じ `sub` で有効期限も長い場合に後継を選びます。トークンの発行と登録は運用担当が行います。 [実装](../sites/support/tickets.py#L59) · [設定](../sites/support/config.py#L63)
4. 同じサイトログインで切り替え前と旧AAT失効後に新規CONVを作成します。失効後は旧AATでのRevトークン取得が拒否されることを確認します。その後、後継AATを使うアプリから投稿し、DevRevでCONVの作成者と質問の `created_by` がRev本人であること、エージェント返答が保存されて画面に表示されることを照合します。
5. 検証後は使用中の後継AATを現行枠に移す運用とし、次回の後継AATを期限前に準備します。後継AATの事前確認に失敗した場合は、旧AATが有効なうちに設定を修正します。現行実装の切り替え判定はJWTの値を読むため、実際の交換成功も確認してください。

テスト組織では、完全なDONを指定して発行した新旧AATの `sub` が一致しました。期限前の切り替えは `CONV-85` で検証しました。自然失効後の検証では、旧AATの交換が `401` になってから、同じログインのkon-111が `CONV-87` を作成し、本人名義で質問を投稿しました。DevRevへの返答保存とチャット履歴への表示も確認済みです。

発行が拒否された場合は、発行者の作成者IDまたは `Admins` 所属、対象DONの組織と種別、既定アカウントかどうかを確認します。AIエージェントのサービスアカウントにはGateway側の発行制限もあります。過去の `aat:act-as` の403は当時のログがなく、拒否箇所は未特定です。 [Gatewayの判定](https://github.com/devrev/gateway/blob/4ac456fdeff0f72820ccccb2b73b6bf007f081d3/tokens.go#L375-L421)

## DevRev Conversation を使うプレビュー

テスト組織でアカウントごとに専用の Support Conversation を作り、その ID を `SUPPORT_PREVIEW_ACCOUNTS` に割り当てます。履歴と権限はログイン済みアカウントの割り当てから解決し、ブラウザから Conversation ID は受け付けません。会話本文は DevRev に非公開コメントとして保存し、保存時の参照 ID で質問と返答を対応づけます。チケット返信は既定で無効です。Webhook の未登録時は画面を表示でき、チャット送信は登録後の構成で有効になります。

## 接続確認と投稿確認

1. **接続確認は明示承認後に行う。** テスト組織、テストデータ専用の CX エージェント、分離した PostgreSQL と HTTPS プレビューを用意する。エージェントが扱うデータと実行できる処理を確認する。テストアカウントは `python -m sites.support.setup add-account <username> <rev|dev> <DevRev-user-DON>` で登録し、対話入力でパスワードを設定する。
2. `POST /support/webhooks/devrev` を `ai_agent_response` で登録し、チャレンジが通ったら Webhook ID と署名鍵を設定する。対象組織での API 経路、必要なトークン種別・スコープ、イベントの外側の JSON と署名の形式を確認する。同じ `session_object` で複数回送信し、返答が履歴に残ること、Vercel の別リクエストから処理状態を読めることを確かめる。チャット履歴はサイトの DB に保存する。DevRev のサポート Conversation やチケットへの連動は別途確認する。
3. **チケットはまず読み取りを確認する。** `works.list` と `works.get` で、テスト組織の Rev ユーザーとチケットの関係、顧客公開範囲、Dev ユーザーの担当とチーム権限の判定に使えるフィールドを確認する。`timeline-entries.list` で本文と公開範囲を確認する。Rev への表示は顧客公開の項目に絞る。プレビューの読み取りは、設定で指定したテストチケットに限定する。Rev は本人が依頼した顧客公開チケットを、Dev は本人担当または DevRev 側で所属が確認できたチームのチケットを閲覧できる。プレビューの返信は既定で無効にする。
4. **投稿は読み取りとは別の明示承認後に行う。** 読み取り対象のうち、専用の `SUPPORT_TICKET_REPLY_FIXTURE` と `support-reply-preview-` で始まる外部参照の両方が一致する顧客公開のテストチケットだけを使う。投稿は直接担当の Dev アカウントに限定し、`timeline-entries.create` で `visibility: external` を指定する。必要なチケットのスコープ、実際の投稿者、顧客からの表示と通知、重複防止に使える `external_ref` を確認する。実顧客チケットと本番環境は検証対象外。


## 専用チケットへの返信の検証（2026-12-02）

- `kon-testtest-111` に連絡先を持たない架空の Rev ユーザーと、今回専用の `TKT-110` を作成した。
- Vercel Preview で直接担当の Dev アカウントが返信を送信し、DevRev のタイムラインを直接取得した。本文が一致する `external` コメントは 1 件で、投稿者は今回使用したトークンの Dev ユーザーだった。新しい Chrome セッションで依頼者の Rev アカウントにログインし、同じ返信を確認した。
- 未ログインは 401、担当外の Dev は 404、閲覧権限のみの Rev と CSRF トークンが無効な担当 Dev は 403 だった。いずれも DevRev に返信を作成しなかった。
- 実顧客チケットへの投稿と既存本番環境の変更は行っていない。テスト返信は `TKT-110` に検証記録として残した。

### 検討事項 — 返信のメール通知

- 通知検証専用の `TKT-112` では、Vercel Preview から送った公開返信が Rev の画面に表示され、社内メモは担当 Dev の画面にだけ表示された。検証用の受信箱にはどちらのメールも届かなかった。
- 現在の返信経路は `timeline-entries.create` でコメントを保存する。公開返信のメール送信条件と経路を検討し、テスト組織で公開返信の到達と社内メモの非通知を確認する。

## DevRev Conversation への履歴保存の検証（2026-12-02）

- `conversation-preview` の Vercel Preview でログインし、同じ会話で質問を 2 回送信した。都道府県名を省いた追質問でも京都を引き継いだ。
- 新しいブラウザセッションで再ログインし、2 往復分を再取得できた。テスト組織 `kon-testtest-111` の `CONV-66` を直接読み、質問と返答の 4 件が非公開コメントとして画面と一致することを確認した。別の Rev アカウントの履歴は空だった。
- Rev の 2 アカウントはそれぞれ `TKT-107` と `TKT-12` を閲覧でき、互いのチケットの詳細は 404 だった。担当 Dev は `TKT-105` の担当情報と社内メモを閲覧できた。プレビューに返信フォームは表示されなかった。
- 外部 DB の追加は不要だった。会話ログは DevRev のテスト Conversation に残し、チケットの書き込みと既存本番のデプロイ・設定変更は行っていない。

## 接続検証の結果（2026-12-02）

- `kon-testtest-111` のテスト用 CX エージェントに対し、`POST /ai-agents.events.execute-async` が 200 を返した。独立した Vercel プレビューで署名チャレンジと `progress`、`message`、`suggestions` を受信した。署名は Base64 でデコードした鍵を使い、受信した本文の HMAC-SHA256 を Base64 に変換して照合した。
- 京都を伝えた会話に都道府県名を省略して追質問すると京都を引き継いだ。同じ追質問を新しい会話に送ると京都は出なかった。サポート Conversation は対象エージェントと実行時刻で検索した範囲で 0 件だった。検証用の受信処理は外部 DB を使用しなかった。
- 実データで Rev の依頼者本人と Dev の担当者が閲覧でき、別ユーザーは一覧から除外され、詳細が 404 になることを確認した。Rev は外部公開コメントのみ取得できた。チーム所属の分岐は自動テストで検証した。テスト組織のグループ 9 件に対応するチーム担当チケットは取得できなかった。
- この回の Vercel 検証は Webhook 受信まで。画面を通した結果は上の「DevRev Conversation への履歴保存の検証」を参照。返信投稿と既存本番デプロイの更新は行っていない。

[Agents async API ガイド](https://developer.devrev.ai/beta/guides/agents-async-api) · [ベータリファレンス](https://developer.devrev.ai/beta/api-reference/ai-agents/ai-agent-events-execute-async) · [Webhook](https://developer.devrev.ai/guides/webhooks)

[チケット一覧](https://developer.devrev.ai/beta/api-reference/works/list) · [チケット詳細](https://developer.devrev.ai/beta/api-reference/works/get) · [返信一覧](https://developer.devrev.ai/beta/api-reference/timeline-entries/list) · [返信作成](https://developer.devrev.ai/api-reference/timeline-entries/create)

### 新ページの業務グループ・Workspace選択

`SUPPORT_PAGE_GROUPS` に `{"customer":["グループDON"],"operator":["グループDON"]}` を設定すると、グループ所属がページ認可の正になります。個人指定・デモ役割へのフォールバックはしません。`SUPPORT_PORTAL_DIRECTORY_TOKEN` をサーバー側で使用し、要求ごとに直接所属を確認します。トークン未設定・取得失敗は許可なしとして扱います。グループ名・他組織のDONは使えません。グループ継承は対象外です。

所属取得は [groups.members.list](https://developer.devrev.ai/beta/api-reference/groups/group-members-list) を使用します。ページ権限はチケットへのアクセス権を付与しません。

`SUPPORT_PAGE_WORKSPACES_ENABLED=true` で、Rev本人に関連付いたWorkspaceを企業別に選択できます。選択値は毎回サーバーで本人の候補と照合し、候補外は404。1件なら自動選択します。問い合わせ側の読み取りは下記の別設定で接続できます。Rev回答側の読み取りは下記の別設定で接続できます。送信は独立設定で有効化します。Revオペレーターには後述の委託範囲による追加絞り込みを適用します。Dev担当範囲は未接続で、Workspace選択だけをチケット認可には使いません。

kon-jpへのグループ作成・所属変更、実設定の有効化・デプロイは未実施です。

### 問い合わせ側のチケット読み取り

`SUPPORT_CUSTOMER_TICKET_READS_ENABLED=true` は既定で無効です。有効化には `conversation-production`、Rev本人の既存ログイン、`SUPPORT_PAGE_GROUPS`、`SUPPORT_PAGE_WORKSPACES_ENABLED=true`、ディレクトリ読み取り資格情報が必要です。個人指定だけでは読み取りを有効化できません。

`/support/customer/?workspace=REV-...` で本人分を表示し、一覧から `ticket=TKT-...` を選択すると詳細・公開返信を表示します。Workspace未選択ではAPIを呼びません（1件なら自動選択）。候補外Workspace・本人以外のReported by・別Workspace・内部公開・不正なチケットIDは拒否します。コメントも対象オブジェクトかつexternalのみを採用します。既存の `/support/tickets` の取得・照合処理を再利用し、管理資格情報をブラウザへ返しません。

この読み取り設定だけでは起票・追加返信・回答は有効になりません。送信は後述の独立設定が必要です。記事は後述の独立設定で接続します。新ページの本番有効化・デプロイは別作業です。

検証記録は [新ページの読み取り検証](support-two-pages-validation.md) を参照。

### Revオペレーターの共有チケット読み取り

`SUPPORT_OPERATOR_TICKET_READS_ENABLED=true` は既定で無効です。既存Revログイン・`conversation-production`・`SUPPORT_PAGE_GROUPS.operator`・Workspace選択・ディレクトリ資格情報に加え、`SUPPORT_OPERATOR_WORKSPACE_ACCESS` へ `{"RevユーザーDON":["委託先Workspace DON"]}` を明示します。これはサーバー側の委託範囲で、本人のDevRev所属との積集合だけを候補に表示します。未登録では対応先を表示しません。

取得処理は以下を確認します。

1. ページの業務グループ所属と、既存Workspace所属・委託範囲。
2. Workspaceと親Accountの実ID、Workspaceの既存 `external_ref`、Accountの既存 `external_refs`（[公式API](https://developer.devrev.ai/api-reference/accounts/get)）。ブラウザから認証用の参照値を受け取りません。参照がなければ拒否し、顧客・Workspaceを新規作成する値で代用しません。
3. 5分のRev本人セッション発行。主体・組織・有効期限を照合し、主体にWorkspaceが含まれる形式では選択先との一致も必須。`rev_info` に検証済みAccount／Workspaceの参照を指定します。
4. 現在のチケット共有が本人、または選択Workspaceで本人が直接所属する設定済みRevグループへ向いていること。グループ所属のWorkspaceは `member_rev_org` で照合します（[公式API](https://developer.devrev.ai/beta/api-reference/groups/group-members-list)）。
5. チケットの組織・ID・Workspaceを管理側メタデータと本人セッションの応答の両方で照合。外部公開は管理側で明示必須。本人向け応答ではvisibilityの省略だけを許容し、internal明示は拒否。管理側の本文を画面表示の代替にしません。本人セッションで拒否された場合は404です。
6. 公開コメントかつ同じオブジェクトの履歴だけを本人セッションで取得。

共有解除直後にRev側の権限伝播が遅れても、管理側の共有メタデータが消えれば表示を拒否します。共有の確認・本文の取得には検証済みの内部API経路を使用します。個別／Revグループ共有の一覧・詳細と、共有解除／Workspaceのグループ所属解除後の拒否を実APIで確認済みです。別Workspace所属だけの場合の実API確認と、正式API契約の確定は公開前の残件です。

Revオペレーターの読み取りに加え、下記の公開回答送信を実装しています。社内Devの本番ログイン・担当範囲解決、記事は後述の独立設定で接続します。個人PATによる他人名義の返信は追加していません。

### Revオペレーターの公開回答

`SUPPORT_OPERATOR_REPLIES_ENABLED=true` と `SUPPORT_OPERATOR_REPLY_TICKETS=["対象チケットDON"]` の両方が必要です。既定は無効・空です。読み取りの有効化・グループ・Workspace・共有の条件も必要で、チケットのReported by・Ownerを変更せず、Workspace指定のRev本人セッションでexternalコメントを投稿します。管理資格情報への代理投稿は行いません。

フォームは許可された詳細画面にだけ出ます。`POST /support/operator/tickets/{id}/replies` でCSRFと、サーバーが発行した送信IDに結び付いた本人・Workspace・チケットを照合し、送信時点の所属・委託範囲・共有も再確認します。入力は空白のみ不可・4000文字まで。直近5フォームをセッションに保持するため、それより古いフォームは開き直してください。

送信IDを本人・対象オブジェクトに結び付けた `external_ref` を使い、保存済みの本文・公開範囲・投稿者を照合します。[公式API](https://developer.devrev.ai/beta/api-reference/timeline-entries/create)ではexternal_refは対象タイムライン内で一意です。同一ID・同一内容の再送は重複を作らず、本文が異なる場合は409。保存結果の通信が途切れた場合は502として履歴確認を促し、同一IDでの再試行は保存済みか確認してから実行します。並行送信による400／409も同じ照合で扱います。

公開回答は、自動テスト・合成データのブラウザ送信に加え、ユーザーが許可したテスト組織kon-testtest-111の架空TKT-118で実API投稿も確認済みです。本人名義・external・本文一致・1件だけの保存・本文差し替え拒否・権限解除後の送信拒否を確認し、一時共有とグループ所属は復元しました。合成コメント1件だけを検証記録として残しています。本番設定・デプロイは変更していません。

### 問い合わせ側の新規起票・追加メッセージ

`SUPPORT_CUSTOMER_CREATES_ENABLED`／`SUPPORT_CUSTOMER_REPLIES_ENABLED` は独立したフラグで、既定はfalse。`SUPPORT_CUSTOMER_WRITE_WORKSPACES` に許可Workspace DONを明示します。業務グループと本人のDevRev所属も要求ごとに照合し、フォームの対象だけでは許可しません。

新規起票には別のサーバー資格情報 `SUPPORT_CUSTOMER_CREATE_TOKEN`、対象の `SUPPORT_CUSTOMER_CREATE_PART`、担当Devの `SUPPORT_CUSTOMER_CREATE_OWNER` が必要です。ユーザー・Workspace・Part・Owner・書き込み資格情報の組織を照合します。ディレクトリ用の読み取り資格情報を起票用へ暗黙に流用しません。

- `POST /support/customer/tickets/new`: 既存Workspaceの親Accountをサーバーで解決し、Reported byはログイン本人で固定。SIerの場合もSIer本人を保持し、対象顧客のAccount／Workspaceを指定します。PartとOwnerも設定値で固定します。ブラウザの任意のRev／Account／Workspace DONを採用しません。
- `POST /support/customer/tickets/{id}/replies`: 本人がReported by、選択Workspace、外部公開の条件を管理側メタデータで確認し、Workspace指定の本人セッションでも取得してから、本人名義のexternalコメントを作ります。
- 両ルートはCSRFと、本人・Workspace・用途（新規／対象チケット）を結び付けた送信IDを照合。直近5フォームを保持します。件名160字・本文4000字まで、空白のみは不可です。
- 新規起票と追加返信はそれぞれ一意なexternal_refを使い、同一IDの再送を保存済み内容と照合します。対象・本文の不一致は409、通信結果不明は502で一覧・履歴確認を促します。

問い合わせ・オペレーターの公開返信保存処理は共通化しました。フォーム送信IDの追加時はセッションのトップレベルへ再代入し、セッションの変更追跡に反映します。これにより画面再読み込みや、送信後の詳細画面からの継続返信でも新しいIDが保存されます。

新規起票・追加返信は模擬APIとローカル合成画面に加え、ユーザー許可後にテスト組織のTKT-120でも確認済みです。SIer本人Reported by・本人名義の返信・各1件のみの保存・内容差し替え拒否・別Workspace拒否を照合しました。本番フラグ・資格情報・デプロイは未変更です。限定検証の対象・投稿内容は [問い合わせ側の検証記録](support-customer-writes-validation.md) を参照。

### 社内Dev担当者（候補実装・本番無効）

社内Dev向けのログイン、担当Workspace・本人／チーム担当のチケット取得、本人名義の公開回答を追加した。Revの会員DB・本人セッションとは分離し、別のスタッフ設定で制御する。初期状態はすべて無効。

`SUPPORT_STAFF_AUTH_MODE=delegated` が既定で、サービス主体の `SUPPORT_STAFF_IDENTITY_TOKEN` から5分のDev本人セッションを発行する候補経路。実APIの当該AATでは403が残る。明示的に `self-token` を選び、`SUPPORT_STAFF_SELF_TOKENS` にDev DON→その本人の資格情報を設定する方式も追加した。同じ本人のsub・期限・dev-users.selfのIDとactive状態を毎回確認し、別人・管理用資格情報への切り替えはしない。self-tokenでは元の本人資格情報を使い、5分セッションへの変換やSSOは行わない。テスト組織では通常ログインPOST・Cookieと内部記事の本文表示・検索まで実APIで確認済み。本番は引き続き無効。設定・確認内容・制限は [社内Dev検証記録](support-staff-validation.md) に記載する。

### 記事A・B・内部の一覧・検索・詳細

`SUPPORT_ARTICLES_ENABLED` は既定false。記事DON→区分の `SUPPORT_ARTICLE_CATALOG`、区分→直接所属グループDONの `SUPPORT_ARTICLE_GROUPS` を明示する。問い合わせ側はA、Rev回答側はA/B、Devは別途社員閲覧グループがある場合だけ内部を含められる。DevRev本来の本人権限も必要で、サイト設定だけで権限を付与しない。

`/support/customer/articles`／`/support/operator/articles` の一覧・検索、各 `/articles/view?id=記事DON&workspace=REV-...` の詳細を追加した。本文・タイトル・検索は本人向け応答だけを使い、管理側はpublishedと区分の照合に限定する。401／403／404、グループ解除、Draft、区分不一致では権限外記事を表示しない。

本文は文字列のextracted_contentをエスケープ表示する。resource.artifactsのdevrev/rt・text/plain・text/markdownにも対応し、本人のartifact取得許可とresource.published_versionを照合して本文を取得する。`SUPPORT_ARTICLE_BODY_DOWNLOAD_HOSTS` は既定空で、確認したDevRevストレージホストのJSON配列を明示する。リッチテキストは既知のタグだけで生成し、画像・埋め込み・危険な属性は表示しない。本文取得は最大256 KiB、通常の一覧では省略し、詳細と検索時に実行する。元URLへのリンクは従来の `SUPPORT_ARTICLE_RESOURCE_HOSTS` のHTTPSホストだけ。カタログは最大50件、検索語120字まで。記事障害で業務ページ全体を止めず、記事欄に失敗を表示する。[本文の設定・検証記録](support-article-bodies-validation.md)を参照。

実APIでも専用A/B記事の閲覧と非対象者のB拒否、所属解除後の拒否を確認した。直接APIの所属解除反映には今回約62秒かかり、即時失効を保証する結果ではない。既存公開記事の本人による本文取得・表示・検索と内部記事・本文のRev拒否も確認済み。Dev本人資格情報方式では内部記事の実閲覧も確認済み。正式API契約・反映時間・Devサービス委任認証の確認が残る。本番では無効を維持する。[記事検証記録](support-articles-validation.md)を参照。

## 問い合わせ・回答ページのチケット属性

チケットを選択すると、PCでは詳細の右側に小さめの文字で「チケット属性」を表示します。狭い画面では詳細の下に配置します。問い合わせ側は顧客本人、回答側はOP本人の認証で取得したチケット応答の全フィールドが対象です。担当者・問い合わせ者・状態・作成日時・Workspace・流入チャネル・カスタム属性など、応答に存在する属性を省略せず表示します。未設定のnull、空配列、false、0も保持します。配列・入れ子の値は「詳細を表示」で展開でき、未知の属性もキー名で表示します。

表示元は認可済みの本人応答だけです。現在の共有・Workspace・外部公開区分の照合に使う管理用メタデータを、属性値の補完には使いません。社内Devの回答ページも、本人資格情報で取得した応答だけを表示します。属性名・値はHTMLエスケープし、値にURLがあっても自動リンクや外部取得を行いません。新しい権限や書き込み機能の有効化は不要です。

## カスタマー追加返信の限定有効化

`SUPPORT_CUSTOMER_REPLIES_ENABLED=true`に加え、`SUPPORT_CUSTOMER_WRITE_WORKSPACES`と`SUPPORT_CUSTOMER_REPLY_TICKETS`の両方で対象を許可します。返信対象には完全なticket DONを指定し、空配列では既存チケットの追加返信を拒否します。後述の署名付きサイト新規チケットは、別途ルーティング設定と署名を確認して許可します。チケットの問い合わせ者・Workspace・顧客公開区分と本人APIによる取得を確認してから、本人Revセッションで保存します。許可外のチケットでは返信フォームを表示せず、直接POSTも拒否します。新規起票の有効化は独立しています。

## サイト新規起票とOPへの自動共有

`SUPPORT_CREATED_TICKET_ROUTING_ENABLED`を有効にし、Workspaceごとの`SUPPORT_CREATED_TICKET_OPERATOR_GROUPS`、チケットEditorの`SUPPORT_CREATED_TICKET_OPERATOR_ROLE`、32文字以上の秘密値`SUPPORT_CREATED_TICKET_SIGNING_KEY`を設定すると、サイト新規チケットだけを担当OPへ自動共有します。対象グループはPAGE_GROUPS.operatorにも含まれている必要があります。

起票先Part・Owner・Account・Workspace・問い合わせ者はサーバーで固定します。依頼者はログイン中のEU/SI本人です。起票・共有用のCUSTOMER_CREATE_TOKENはサービス主体（svcacc）だけを受け付け、Dev主体の個人資格情報では新規起票を有効化しません。サービス資格情報はサーバーだけで使用し、OP回答と顧客返信は各本人のRevセッションで保存します。

新規チケットの外部参照に、送信ID・依頼者・Account・Workspace・Part・Owner・回答グループ・ロールを結び付けたHMAC署名を保存します。本文や秘密鍵は署名参照へ含めません。共有完了を読み返してから受付成功を返し、設定失敗時も同じフォームの再送で同じチケットへの共有を修復します。

この署名、作成主体、現在の設定とネイティブ共有が確認できる新規チケットは、静的なチケットID追加なしで顧客の追加返信とOPの回答が可能です。共有解除・Workspace違い・署名改変・対象外グループは許可しません。従来チケットは引き続きCUSTOMER_REPLY_TICKETS／OPERATOR_REPLY_TICKETSで限定し、署名のない既存データを自動採用しません。自動ルーティングが無効のとき、静的な返信許可リストの空配列は全件拒否です。

## カスタマー用PLuGチャット

`SUPPORT_CUSTOMER_PLUG_ENABLED=true`とkon-jpの公開`SUPPORT_CUSTOMER_PLUG_APP_ID`で、お問い合わせページとカスタマー向け記事ページに、JavaScriptで通常のPLuGチャットボタンを右下へ表示します。ページ内のチャット専用パネルやカスタムランチャーは設けません。EU／SIの既存customerグループ所属と会員ログインが必要です。OP・未ログイン・別組織のapp_idは拒否します。

サーバーは既存AATから5分の本人Revセッションを発行します。ブラウザに渡すのは短命の本人セッションだけで、AAT／PATは渡しません。氏名・メール・所属の更新や匿名ユーザー作成のためのtraits送信は行いません。認証できない場合は匿名で初期化せず再試行を案内します。SDKのfetchSessionTokenで更新し、ログアウト時にはshutdownします。

CSPのPLuG許可はcustomerページに限定し、SDKスクリプトの配信元を固定します。セッション録画は無効です。新規チケット起票やDevユーザー返信の有効化とは独立しています。

### Brand Test専用PLuGの再現資料

専用PLuG・Portal日本語化・surface付きAAT本人認証・共通スターター除外・ブランド限定CX配備の手順は[support-brand-plug-runbook.md](support-brand-plug-runbook.md)、本番検証結果は[support-brand-test-production-validation.md](support-brand-test-production-validation.md)を参照。認証情報を含まない[リクエスト例](examples/brand-plug-api-requests.json)と[専用CXガイダンス](examples/brand-test-cx-guidance.md)を同梱している。
