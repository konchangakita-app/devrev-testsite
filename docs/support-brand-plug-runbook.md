# ブランド専用PLuGと日本語ポータルの再現手順

検証日: 2026-12-17。DevRev内部APIを利用する手順。公開APIの安定契約とは異なるため、別組織へ適用する際は現行スキーマと実応答を確認する。

## 構成と認証

- Brand、専用Portal、専用PLuG設定を同じ組織へ作る。既存の共通PLuGは再利用・付け替えしない。
- 設定作業: 許可された管理者PATをメモリで使用する。チャット/本番サーバーへPATを登録しない。
- 実行時: サーバー内AATからログイン本人の短期Revセッションを発行。SDKには公開アプリIDと短期セッションだけを渡す。
- 本リポジトリはkon-jp向けの組織検証・グループ/ユーザー対応を持つ。他組織へ実装を移す際はKON_JP_TENANT相当の許可組織設定、AAT、本人external_ref、閲覧グループを対象組織へ合わせる。ID例の置換だけで既存実装が他組織に接続できるとは扱わない。
- **重要**: `rev_info.surface_id`に専用PLuGのDONを指定する。SDKのapp_idだけを変えても、既存セッションではブランドなしの会話が作成され得る。
- 日本語設定はPortalとPLuGで独立。組織の表示言語やSDKのlocaleだけではPortal本体の言語登録は完了しない。

## 事前の記録

GET `/internal/plug-settings.list`、`/internal/portals.list`で既存IDを確認し、対象Brand・Portal・PLuGを特定する。更新前の対象設定、共通設定、スターターのdisplay_expressionとinteractionsをアクセス制限した場所へ保存する。API全応答をそのままリポジトリへ置かない（integration key、署名付きURL等が含まれ得る）。

APIホストは`https://api.devrev.ai`。各リクエストにBearer認証。本文・ヘッダー・トークンをログへ出さない。JSON例の`<...>`は読み戻したIDへ置換し、ハードコードした他組織のIDを使わない。

## 作成・接続

1. Brandを作成し、その配下にPortalを作る。APIの場合はPOST `/internal/portals.create`でname、display_name、brandを指定する。既存なら再作成せずlist/getでIDを確認。
2. GET `/internal/plug-settings.list?brand=<BRAND_DON>`で重複確認。存在しなければPOST `/internal/plug-settings.create`。

```json
{
  "name": "Example Brand Support", "status": "draft", "brand": "<BRAND_DON>",
  "locale": "ja-JP", "disable_plug_chat_window": false,
  "web": {
    "styling": {"launcher": {"alignment": "right", "spacing": {"bottom": "20px", "side": "20px"}}},
    "tabs": [{"type": "home", "enabled": true, "order": 1}, {"type": "conversations", "enabled": true, "order": 2}],
    "components": [{"type": "welcome", "enabled": true, "order": 1, "greeting": "お問い合わせをお手伝いします"}, {"type": "create_conversation", "enabled": true, "order": 2, "text": "チャットを開始", "description": "サポートへのお問い合わせ"}]
  }
}
```

orderは1以上。取得した専用PLuGのbrandが一致することを確認する。作成の再試行前には必ずlistで存在確認する。応答のsetting.integration_keysから失効していない公開SDKキーを取り出す。DONと公開SDKアプリIDは区別する。

3. POST `/internal/portals.update`。

```json
{"id":"<PORTAL_DON>","configuration":{"plug_widget_enabled":true,"plug_widget_app_id":"<PLUG_SETTING_DON>"}}
```

`configuration`はトップレベル。`update`で包まない。getでフラグとIDを再取得し、共通ポータルが変わっていないことを比較する。

## 日本語化

Portal: GETのsupported_languagesを保持し、ja-JPがなければ追加する。POST `/internal/portals.update`にid、preferred_locale=`ja-JP`、supported_languagesを送る。

```json
{"id":"<PORTAL_DON>","preferred_locale":"ja-JP","supported_languages":[{"language_code":"en-US","is_published":true},{"language_code":"ja-JP","is_published":true}]}
```

これは英語のみの初期Portal向け例。既存の他言語や公開状態を上書きしない。

PLuG: POST `/internal/plug-settings.update`に専用idとsupported_languages、published_languagesを設定。既存の言語を保持して日本語を追加する。日本語専用の新規設定では次を実測。

```json
{"id":"<PLUG_SETTING_DON>","supported_languages":[{"language_code":"ja-JP","is_published":true}],"published_languages":["ja-JP"]}
```

APIのlocale返却が`ja_jp`でも、supported_languagesの言語タグは`ja-JP`だった。Portal管理画面の一般/外観両方で日本語を確認する。ブランドごとの言語UIが未提供でも、この設定経路はkon-jpで成功した。他組織での利用可否は個別確認する。

## 本人認証・設置

AATを使いPOST `/internal/auth-tokens.create`。

```json
{"rev_info":{"user_ref":"<ログイン本人の既存external_ref>","surface_id":"<PLUG_SETTING_DON>"},"expires_in_mins":5,"requested_token_type":"urn:devrev:params:oauth:token-type:session"}
```

公開`/auth-tokens.create`はsurface_idで400となり、内部APIではAATで201になった。本人sub、組織、有効期限を検証。user_traitsで既存ユーザーを書き換えない。ブラウザ入力のuser_refやsurface_idをそのまま信用しない。

SDK: 公式plug.jsをロードし、公開app_id・本人session_token・fetchSessionToken・locale=`ja-JP`・enable_default_launcher=true・widget_alignment=right・spacing20pxでinitする。セッション録画は無効。init後にonEvent登録。ログアウト時shutdown。認証失敗時の匿名フォールバックは禁止。

本リポジトリでは`sites/support/plug.py`で公開アプリIDからsurface DONを検証・抽出し、`tickets.py`のrev_sessionに渡す。既存のCSRF付きセッション発行エンドポイントとグループチェックは維持。環境変数はSUPPORT_CUSTOMER_PLUG_ENABLED=trueとSUPPORT_CUSTOMER_PLUG_APP_ID（専用の公開アプリID）。SUPPORT_*以外の共通PLuG設定は変更しない。

## 共通スターターの混入対策

ブランド設定だけでは既存スターターやワークフローは自動分離されない。GET `/internal/snap-widgets.list`をnamespace=plug_nudge、type=starter_message_nudge、status=publishedで確認。

**共有設定の更新には対象を明示した承認を得る。** 元の表示条件を保存し、条件を`元条件 AND 専用PLuGではない`へ変える。元条件なしは後者だけをAND配列へ入れる。既存の本文・interactions・公開状態は変更しない。

```json
{
  "id":"<STARTER_WIDGET_DON>","type":"starter_message_nudge","starter_message_nudge_type":"native",
  "display_expression":{"operator":"and","operands":[
    {"type":"expression","operator":"or","operands":["<元条件のoperandsをそのまま配置>"]},
    {"type":"condition","condition_type":"plug_setting_id","operator":"neq","value":"<PLUG_SETTING_DON>"}
  ]}
}
```

上は構造説明用で、そのまま送信しない。元条件をdictとしてtype=expressionを付けて入れる。ウィジェットの種別は実データに合わせる。今回のnativeスターター更新はtypeとstarter_message_nudge_typeの両方が必須だった。

全3件の読み戻し、既存PLuGでは元条件どおり、専用PLuGではfalseになることを検証。過去の会話には既存AIが残るため、除外後は新規会話を作って確認する。

## 合格条件と実測

- [ ] 専用PLuG・PortalのIDとBrandが一致、共通設定不変
- [ ] Portal日本語が公開・デフォルト。PLuGも日本語
- [ ] EU本人で新規会話を送信し、APIで作成者とbrandを確認
- [ ] 予約スターターがなく、レストランAIへ自動割当されない
- [ ] 相手の返信がEU画面に届く
- [ ] PC右下ボタン、モバイル、再読み込み後の会話履歴
- [ ] SI本人確認、OP/匿名のカスタマーセッション拒否、CSRF不正拒否
- [ ] デプロイ後の指定URLで再確認

kon-jpのCONV-219では、新規EU送信→Brand Test所属/AI未割当をAPI確認→合成テスト会話にOPのみ参加設定→AATで発行したOP本人Revセッションで公開返信→EU画面の受信を確認。これは**参加済み会話の返信検証**であり、新規チャット全部へのOP自動割当やOP用チャット一覧UIを実装したという意味ではない。AI応答が必要ならBrand Test専用エージェント/ワークフローを別途設計する。

## 復旧

本番アプリIDとデプロイを以前のものへ戻す。スターターは保存した元条件へ戻す（型指定を維持）。Portalの接続・言語も記録した変更前へ戻し読み戻す。新規PLuG・会話を自動削除しない。PATは破棄/失効運用に従い、本番環境へ残っていないことを確認する。

## Brand Test専用CXエージェントの作成・配備

実測エージェントはai_agent/43（Brand Test CXエージェント）、ブランドspaceはspace/KpFMnmon。ガイダンスの再現元は[brand-test-cx-guidance.md](examples/brand-test-cx-guidance.md)。レストランエージェントのプロンプト・スキルを複製していない。

1. brands.getでブランドのspace.idを取得。
2. ai-agents.createにname、goal、guidance、space、access_level=publicを指定。knowledge.include_all_objects=false、articleのcaveats_v2をtarget.brands intersects [BRAND_DON]へ制限する。ツール・予約操作・会話メモリーは追加しない。
3. ai-agents.updateでpublish_changes=trueを指定し、ai-agents.getでガイダンスとspaceを再取得。
4. 新規workflows.create（専用タイトル、ブランドspace）で配備フローを作る。作成時にドラフト版が自動生成されるので、workflow-versions.listで取得する。重複したworkflow-versions.createは不要。
5. workflow-steps.createでConversation Createdトリガーを作成し、入力_filterへ**brandが対象DONに等しい条件**を指定。イベントbrandがID文字列/要約オブジェクトどちらでも比較できる式で評価する。
6. Talk to Agentアクションを作成。agentは専用ID、objectはトリガー出力.id、visibility=external、panel=customer_chat、respond_to_user_types=[rev_user]、respond_as_ai_agent=true。trigger.next_stepsで接続。
7. 初回有効化はworkflows.update-statusのstatus=active。ドラフトへworkflow-versions.publishを直接送る方式とは異なる。有効化は非同期なので、workflows.getでactiveとpublished版を確認するまで待つ。
8. 新規会話で検証する。過去にレストランAIが割り当てられた検証会話には新しいフローを遡及適用しない。

この基本エージェントは接続・問い合わせ案内用。A/B記事のブランド移行と検索認可の検証は別工程であり、全記事の利用を許可していない。既存UIに記事A/Bが見えることと、エージェント検索で使えることは別。

### 配布用セット

- この手順書: 全体構成、API、認証、スターター対策、CX配備、合格条件、復旧。
- [APIリクエスト例](examples/brand-plug-api-requests.json): IDと認証情報を分離した汎用JSON。既存配列へのマージとプレースホルダー置換が必要。
- [CXガイダンス](examples/brand-test-cx-guidance.md): デモ用案内・禁止操作・日本語方針。
- [kon-jpの作業記録](support-brand-test-migration.md): 実ID、試行と結果、適用範囲。
- [本番検証報告](support-brand-test-production-validation.md): デプロイ・会話・認証境界の証拠。
- 実装と単体検証: sites/support/plug.py、sites/support/tickets.py、tests/test_support_plug.py。

### 今回判明した失敗例

| 症状 | 原因・対応 |
|---|---|
| PLuGスイッチが操作不可 | ブランドに紐づくPLuG設定が存在しない。専用設定をAPI作成し接続する |
| 言語メニューに英語だけ | Portalのsupported_languagesへAPI追加しpreferred_localeを変更する |
| 新PLuGでも会話brandが空 | AATからの短期本人セッションにsurface_idがない |
| surface_idで400 invalid_field | 公開認証APIではなく内部auth-tokens.createを使う |
| WebComponents Order 0で400 | 表示順は1始まり |
| スターター更新のdiscriminatorエラー | typeとstarter_message_nudge_typeの両方を実データと同じ種別にする |
| エージェント作成403 | ブランドspaceだけでなく知識のブランドcaveatも必要。権限/反映も確認 |
| workflow-versions.createで既存draftエラー | workflows.createが初期draftを自動作成。listで再利用 |
| 初回active要求直後に状態がactiveでない | 非同期反映。読み取りでactiveを確認し、公開済み版のstepsを再更新しない |
| 検証文字列の一部がNo accessになる | TKT/PROD等に似た文字列をUIがオブジェクト参照として描画する場合がある。内容の秘匿漏れではないが、検証マーカーは英字だけにする |

検証履歴の古い会話は残る。スターター除外前のレストランAI応答を削除/書き換えない。新規会話が専用CXへ接続されることを確認する。
