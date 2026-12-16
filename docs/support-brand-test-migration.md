# Brand Testへの移行調査・手順

**最新結果: 専用CX応答を含め本番設置完了。** [本番検証報告](support-brand-test-production-validation.md)と[他組織向け再現手順](support-brand-plug-runbook.md)を参照。以下は未確定だった時点も含む時系列の調査記録であり、現在状態は本番検証報告を優先する。

## 2026-12-17: 日本語化と送受信検証（本番サイト切替前）

- PATによる設定作業で、専用portal_preferences/1へja-JPを公開言語として追加し、preferred_localeをja-JPへ変更。英語も保持した。API読み戻しで確認し、共通ポータル全応答の不変をassertした。
- 専用plug_setting/2の日本語公開言語も設定。SDKアプリIDは既存setting/1ではなく専用設定のintegration keyを使用した。
- 本番切替前のループバック限定ページに、リポジトリと同じcustomer-plug.jsを読み込み、既存AATからEU本人の5分セッションを発行して確認した。ローカルにPATは渡していない。
- surface_idなしでは会話217がブランドなしで作成された。接続設定だけでは本人セッションのブランドが決まらないことを実測した。
- 認証修正: 専用アプリIDからplug_setting DONを取り出して同一組織を検証し、rev_info.surface_idへ設定する。surface指定時は`/internal/auth-tokens.create`を使う。公開auth-tokens.createは当該フィールドで400、内部APIは既存AATで201を確認。チケット等の従来セッション経路は変更しない。
- 修正後の会話CONV-218はBrand Test付き・作成者EUであることをAPI確認。日本語チャット画面で検証文字列BT-20261217-BRANDを送信し、その後のAI応答が同じ画面に届くことを確認した。予約作成・変更は要求していない。
- **設置前の未解決事項**: 組織共通の予約向けスターターメッセージとレストラン用AIが専用PLuGにも表示される。ブランドを指定しただけでは共通スターターは除外されない。
- 対応案は、既存スターター3件（snap_widget/347,342,341）の表示条件を保存し、元条件AND「plug_setting_id != setting/2」とする。既存設定を削除/停止せず、専用PLuGのみ対象外にする。元条件はローカル検証用バックアップへ保存済み。
- この共有設定更新は自動承認レビューで拒否され、更新コマンドは実行されなかった。理由はBrand Testの設置依頼だけでは既存の共有本番ワークフローへの永続変更の明示承認がなく他サイトへの影響があるため。ユーザーの具体的な承認を得てから実施する。
- 指定VercelページのアプリID切替・デプロイは未実施。予約向けフローが混入した状態での切替は検証完了扱いにしない。

## 2026-12-17: PATによるAPI設定を実施

ユーザーから今回のAPI設定でPAT利用の許可を得た。保存済みkon-jp PATを実行プロセス内で取得し、所属組織を確認。PATを本番環境変数・リポジトリ・検証ログへ保存していない。サイト実行時のPAT禁止方針は維持する。

- `plug-settings.list`で既存は共通`plug_setting/1`のみ、Brand Test指定の一覧は空であることを確認。
- `/internal/plug-settings.create`で`Brand Test Support`を新規作成。IDは`don:core:dvrv-jp-1:devo/6M2YuzjOnn:plug_setting/2`、brandは`don:core:dvrv-jp-1:devo/6M2YuzjOnn:brand/1`。
- 設定はdraft、日本語locale（返却値`ja_jp`）、チャット無効化false、右寄せ・余白20px、Home/Conversationsタブ、日本語の挨拶/会話開始ボタン。記事検索やチケット作成の機能は追加していない。
- 作成APIはcomponentのorderに0を許可せず400を返した。1始まりへ修正後に成功。エラー後もブランド一覧を確認してから作成し、重複を避けた。
- 専用ポータルは`don:identity:dvrv-jp-1:devo/6M2YuzjOnn:portal_preferences/1`。`portals.update`でconfigurationのplug_widget_enabled=true、plug_widget_app_idを新規setting/2へ設定。
- 同じ認証で`portals.get`を読み戻し、接続ID・有効フラグをassert。共通ポータルの全応答が変更前と一致することもassert。
- 別プロセスの再取得でも専用PLuGのbrand・locale、専用ポータルの接続、共通ポータルのsetting/1維持を確認。共通PLuGは更新APIの対象としていない。
- 管理画面を新しいタブで開き、Brand Test SupportのPLuGウィジェットがcheckedかつ操作可能になっていることを確認。UI機能フラグは変更していない。

完了範囲は**専用PLuGの作成・ブランド関連付け・専用ポータルでの有効化とAPI/UI読み戻し**。PLuG設定はdraftのままで、利用者としてのチャット起動・送信・AI応答・OP対応は未検証。ポータル言語は英語のまま。専用PLuGのlocale設定だけでポータル本体が日本語化したとは扱わない。自作VercelサイトのアプリID切替も未実施。

## 2026-12-17: API定義・画面実装の照合による訂正

GitHub接続で現行gatewayのAPI定義とポータル画面実装を読み取り確認した。**UI切替機能の有効化をAPI経路の必須条件にする必要はない**。先のUI提供待ちという案内を訂正する。以下はソースで確認した契約であり、kon-jpへの更新実行・認可成功・本番適用は未検証。

1. `GET /internal/plug-settings.list`は`brand`フィルターを持つ。まずBrand Testの専用設定が既存か調べる。
2. `POST /internal/plug-settings.create`には`name`・`status`・`web`のほか`brand`を指定するフィールドがある。新規専用設定を作成時からBrand Testへ紐づけられる。`locale`、`disable_plug_chat_window`、`supported_languages`、`published_languages`も定義されている。作成時はまずdraftとして設定内容と返却IDを読み戻す。
3. 既に専用設定を作成済みなら`POST /internal/plug-settings.update`の`id`・`brand`で関連付け可能。既存の共通setting/1を更新対象にしない。
4. `GET /internal/portals.list` / `portals.get`でBrand TestのポータルIDを確定する。`POST /internal/portals.update`では`id`に加え、トップレベルの`configuration`内へ`plug_widget_enabled: true`と`plug_widget_app_id: <専用PLuG設定DON>`を指定する定義がある。`update`はinline指定なのでJSONを`update`で包まない。
5. 画面実装はブランドでPLuG一覧を取得し、設定0件またはロード中の場合にポータルのスイッチをdisabledにする。有効化時には取得したPLuG設定IDを`plugWidgetAppId`に設定する。従って、専用PLuG設定の欠如が今回の画面状態を説明できる。ただしkon-jpで一覧APIを呼んだ結果による確定ではない。

### 認証上の区別

PLuGのcreate/update/listはAPI定義上`aat_allowed: true`。AAT経路を検討できるが、現在のサービスアカウントに必要な権限があることまでは保証しない。Portalのupdate/list/getには同じAAT許可指定がなく、既存PLuG用AATだけで全工程を実行できるとは扱わない。PATは使用しない。ポータル設定を更新できる非PATの認証経路を別途確定する必要がある。

### 日本語について得られた追加情報

`portals.update`のUpdatePortalPreferencesには`preferred_locale`、`language_code`、`supported_languages`がある。言語要素は`language_code`と`is_published`。日本語の設定経路はAPI定義上存在するため、「方法が存在しない」とは言えない。既存の配列を読み取って保持しつつ日本語を追加する形を検討できるが、共有言語一覧の検証・機能展開状況・現行本番APIの認可と挙動は未確認。PLuGの日本語設定とPortalの日本語設定は別々に読み戻す。

API実行時の合格条件は、作成前一覧→作成レスポンス→再取得でID/brand一致、共通setting/1不変、ポータルの専用IDと有効フラグ一致。表示検証とテスト会話のbrand確認まで終わって初めて接続完了とする。今回はソース調査のみで更新APIは送信していない。

## 2026-12-17: ブランド専用PLuGの利用経路を確認

接続済みDevRevの関連開発記録から、専用PLuG設定を作成してブランドへ関連付ける具体的な経路が存在することを確認した。先の「更新方法未確認」は公開仕様の調査結果であり、内部の関連記録ではブランド指定の設定更新手順が示されていた。非公開課題の本文・他社情報は本リポジトリへ転載しない。

- 必要な手順は、組織に対するPLuG設定切替UIの提供確認→専用PLuG設定を新規作成→専用設定をBrand Testへ関連付け→ブランドポータルで有効化→専用アプリIDで検証。
- 類似事例では、設定切替UIの機能フラグを組織単位で有効にする製品側対応が必要だった。kon-jpのフラグ値は取得しておらず、未有効と断定しない。
- kon-jpのPLuGチャット画面を再確認したが、設定切替・新規設定作成の入口は表示されなかった。従来の`plug_setting/1`由来アプリIDと共通日本語設定が表示されていた。
- 既存`plug_setting/1`をブランドへ付け替える方法は採らない。他サイト・既存ポータルが利用しているため、専用設定の新規作成が必要。
- 関連記録の更新例だけでは、専用設定の作成API・現行スキーマ・利用可能な非PAT認証の権限は確定できない。今回更新APIやフラグ変更は実行していない。
- Brand Testで利用する方法は見つかったが、現時点で利用可能にはなっていない。製品側へkon-jpでの設定切替UIの有効化と専用設定作成/ブランド関連付けの対応可否を確認する必要がある。問い合わせは未送信。

接続後のセルフチェック: 専用PLuGのbrandがBrand Testと一致、既存PLuG/アプリIDが維持、専用ポータルで有効、テスト会話のbrandを読み戻し、EU/SI本人認証とA/B記事認可を確認する。AIエージェント関連付け・会話からチケットへのブランド継承・OP Revの会話回答権限は別途検証する。多言語対応の未完了事項も独立して残る。

## 2026-12-17: ブランド日本語設定の追加セルフチェック

- 専用ポータルの「一般」言語設定をDOMとスクリーンショットで照合した。「言語を追加」は説明見出しで、操作可能な追加ボタンはなく、言語表は英語1行のみだった。
- 「外観 → コンテンツとローカライズ」の言語メニューも開いたが、候補は英語のみだった。外観側から日本語を追加する経路も確認できなかった。
- 組織共通の「カスタマーポータル言語設定 → 言語を追加」メニューを開いた。ブランド/ポータル指定はなく、登録済みの日本語は追加候補に現れない。日本語の削除・再登録やデフォルト切替は行っていない。
- 接続済みDevRevの開発記録も読み取り検索し、ブランドごとの言語設定に関する開発・移行作業が未完了である旨の関連記録を確認した。kon-jpへの展開状況や回避策の有無までは分からないため、製品全体で未対応と断定しない。非公開の詳細はこの文書へ転載しない。
- 「変更を適用」が無効なままであることを確認し、設定変更は行っていない。

次の確認先は製品側。Brand Testの`ja-JP`追加について、ブランドごとの言語設定機能の提供状況、共有言語一覧の移行状況、正式な手動設定/APIの有無を確認する。組織共通設定の再登録や、推測した内部APIの更新は解決手順に含めない。問い合わせ自体は送信していない。

## 2026-12-17: APIによるPLuG有効化・日本語の追加調査

設定変更や更新APIの試行は行わず、公式公開仕様・接続ツールのアクション一覧・管理画面を確認した。

### PLuG

- 公開/Betaドキュメントを調査した範囲では、ブランド専用ポータルのPLuGスイッチを更新する公開APIは確認できなかった。「APIが存在しない」ことの証明ではなく、サポートされる更新方法が未確認という判定。
- `brands.update`の公開スキーマはid・name・descriptionで、ポータル機能やPLuGの有効化フィールドはない。
- 接続済みComputer by DevRevのdiscover_schemaが返した41アクションにもポータル/PLuG/言語設定更新はなかった。
- Web SDKには`disable_plug_chat_window`（既定はチャット有効）と`enable_default_launcher`がある。しかしこれらは自作サイトに埋め込むSDKの表示制御で、ブランドポータル設定の更新・ブランドへの会話所属を意味しない。
- 公式のSDKトラブルシューティングには`plug-settings.get`という取得リクエストの記載がある。これだけでは対応するupdateの存在・リクエスト仕様・権限は分からない。推測した内部更新APIやフィールドを送信していない。
- 次に必要なのはDevRevから、Brand Test専用ポータルでPLuGがdisabledになる条件、ブランド指定可能な正式な接続方法、設定更新APIの公開/内部サポート状況とスキーマを得ること。無効なUIをAPIで強制的に回避できるとは扱わない。

### 日本語

- 公式ドキュメントでPortal/PLuGは`ja-JP`をサポートする。
- kon-jpの「言語と地域」では組織・本人・PLuG・カスタマーポータルが日本語。PLuG/カスタマーポータルには英語と日本語が登録され、日本語がデフォルトになっていた。
- 共通ポータル設定にも英語と日本語の2行があり、日本語がデフォルト、有効であることを確認した。
- 対照的にBrand Test専用ポータルの言語表は英語1行だけ。デフォルト言語メニューを開いてもEnglishのみで、日本語を選ぶことはできなかった。組織の日本語未登録が原因ではない。ブランド単位の多言語登録方法や制約は未確定。
- 現行自作サイトの`customer-plug.js`はすでに`locale: 'ja-JP'`で初期化している。このSDK設定は専用ポータルの言語登録/公開とは別。
- 公式手順では言語追加後、言語ごとの表示文言・公開状態を設定し、対応言語の記事/コレクションを用意する。Brand Testでの追加手段が確認できた後に、この手順を適用する。表示言語の変更で既存記事本文が自動翻訳されるとは扱わない。
- ブランド専用ポータルの言語を更新する公開APIも今回の範囲では未確認。組織共通の日本語設定を変更して解決を試みる必要はない。

### 追加参照

- [ブランド更新API](https://developer.devrev.ai/beta/api-reference/brands/update)
- [Web SDKメソッド](https://developer.devrev.ai/sdks/web/methods)
- [Web SDKトラブルシューティング](https://developer.devrev.ai/sdks/web/troubleshooting)
- [Portal/PLuGの多言語設定](https://support.devrev.ai/en-US/devrev/article/UTCG6oLa-multilanguage-support-for-the-customer-portal-and-plug)

## 2026-12-17: 専用ポータル作成結果

ユーザーの作成指示に基づき、kon-jpのBrand Test配下で表示名`Brand Test Support`、フォーム上のポータル名`brandtestsupport`を指定して作成した。ブランド一覧→Brand Test→ポータルと再度開き、作成フォームではなく同名の設定画面になることを確認済み。

- [専用ポータル管理画面](https://app.devrev.ai/kon-jp/settings/brands/don%3Acore%3Advrv-jp-1%3Adevo%2F6M2YuzjOnn%3Abrand%2F1/portals?activeTab=general)
- 作成直後から公開状態。公開メニューでは「ポータルを公開」が無効、「ポータルを非公開にする」が選択可能だった。公開操作は追加で行っていない。
- 初期設定はログイン有効・既存のすべてのコンタクトが対象。認証やグループ設定は変更していない。
- ナレッジベース・チケット管理・AI検索等はオフ。記事、チケットの移行は実施していない。
- **PLuGウィジェットはオフかつdisabled**。DOM上も`aria-checked=false`、`disabled`属性ありを確認。画面に理由の表示はなく、権限・機能提供状況等の原因は未確定。無効状態を迂回して変更していない。
- 専用画面のデフォルトURL欄は`https://support.devrev.ai/kon-jp`を表示した。`brandtestsupport`を含む独立URLは表示されていないため、推測したURLは案内しない。公開エンドポイントでのブランド選択は未確認。
- 組織のPLuGチャット設定には従来の`plug_setting/1`由来アプリIDが引き続き表示された。専用アプリIDの自動発行やBrand Testとの接続完了は確認できない。
- 既存サイトの環境変数・デプロイ・共通PLuG設定は変更していない。テスト会話は送信していない。PATは使用していない。

判定: **専用ポータルの作成・保存確認は完了。PLuG接続は未完了**。次に確認するのは、ブランドポータルでPLuGが無効になる条件と、ブランドへ会話を紐づける正式な設定方法。現状を専用PLuG利用可能とは扱わない。以下の2026-12-16の未作成記述は作成前の調査記録として残す。

調査日: 2026-12-16。管理画面の読み取り・公式仕様・実装の照合のみ。DevRevへの更新、ポータル作成、公開、環境変数変更、デプロイは未実施。PATは使用していない。

## 確認結果

- kon-jpのBrand Test: `don:core:dvrv-jp-1:devo/6M2YuzjOnn:brand/1`。
- ブランド詳細にはメンバー、ロール、チケット、会話、エージェント、ポータルの入口がある。
- 「チケット」は一覧ではなくブランド向けオブジェクトカスタマイズへの入口だった。これだけでは既存チケットの所属変更方法を証明しない。
- ブランドのポータル入口では表示名を要求する作成ダイアログになった。作成せずキャンセルした。
- ブランドのエージェント入口ではAgent StudioのBrand Testフィルターが付き、「エージェントがありません。」と表示された。
- 組織共通のPLuGチャット画面には従来の`plug_setting/1`由来のアプリIDが表示され、現在のサイト設定と一致する。Brand Testへの接続を示す設定は今回確認できなかった。
- 組織共通ポータル設定とブランド専用ポータルの作成入口は別に存在する。ブランド作成だけで既存PLuGや自作サイトが切り替わるという証拠はない。

## ポータル・PLuGの関係についての判定

Brand Test用のポータルを作る入口までは確認できた。ただし、専用ポータルがまだないため、作成後にPLuG設定が追加されるか、専用アプリIDが発行されるか、SDKのブランド指定が別途必要かは未確定。ポータルとPLuGが1対1で自動接続されるとは断定しない。既存アプリIDのままブランドIDを推測でSDKへ追加しない。

会話APIには`brand`があるため、会話のブランド所属というデータモデルは確認できる。一方、PLuGが作成する会話への自動付与や、会話から変換するチケットへの継承は実動作確認が必要。

## 現在のコードとの照合

- `sites/support/plug.py`: アプリIDがkon-jpのものかを確認するが、Brand Testへの所属は確認しない。認証は既存AATから本人Revセッションを発行する。
- `sites/support/static/customer-plug.js`: `app_id`と本人セッションでSDKを初期化。ブランドパラメーターはない。
- `sites/support/articles.py`: 記事カタログ、A/B閲覧グループ、公開状態、本人APIの認可を確認。ブランド一致の確認はない。
- `sites/support/customers.py`: 新規チケットの準備済みペイロードにブランド指定はない。新規作成は引き続き無効。
- `sites/support/operators.py` / `tickets.py`: 本人の閲覧権限・ワークスペース等で制御。ブランド専用の絞り込みはない。

## 移行対象

| 対象 | ID | 維持する条件 |
|---|---|---|
| 記事A | ART-151 / article/151 | EU・SI・OP、KB_A_Readers(group/27) |
| 記事B | ART-152 / article/152 | OPのみ、KB_B_Readers(group/28) |
| デモチケット | TKT-351〜353 | 依頼者EU、既存Account/Workspace、担当者、Part、共有を維持 |
| 公開返信 | TKT-351のEU・OP返信 | 本文・著者・件数・公開範囲を維持 |

ブランドのメンバー・ロールとRev閲覧グループは同一視しない。OPをブランドメンバーへ追加するときは、Revを対象にできるかと権限効果を先に確認する。記事・チケットの共有を広げて移行を成立させない。

## 実施手順とチェックポイント

1. **移行前記録**: 対象5件を再取得し、現在のブランド（未設定を含む）、ID、公開状態、共有、本文バージョン、Workspace、担当者、返信件数を保存する。既存資料だけで現状値を決めつけない。認証情報・署名付きURLは保存しない。
2. **ポータルの箱作成**: Brand Test配下に専用ポータルを作り、ID・ブランド・URL・公開状態を読み戻す。作成直後に公開されるかも確認し、既存ポータルのドメインや認証を上書きしない。
3. **PLuG接続確定**: 作成後のポータル設定にある公式の埋め込み情報、PLuG設定、アプリIDを確認する。専用設定が見つからなければここで切替を保留し、公式にサポートされる接続方法を確認する。専用アプリIDの発行を前提条件にしない。
4. **記事Aを先行移行**: `articles.update`の`id`・`brand`だけで変更する方針。更新後にブランド、共有、本文・公開バージョンを読み戻し、EU/SI/OPで本文表示、匿名拒否を確認。本文や共有を同時更新しない。
5. **記事Bを移行**: 同じ手順でOP閲覧可、EU/SI閲覧拒否を確認。直接URL・検索結果・PLuGの記事検索/AI回答の各経路でBや内部記事が漏れないことを確認する。画面から消えるだけでは合格にしない。
6. **チケット1件で方法確定**: TKT-352を先行対象に、管理画面でブランド属性の有無・変更可否を確認する。APIを使う場合はticket型の現行スキーマと利用可能な認証を先に確認する。今回の公開ドキュメント本文だけではticket型のブランド更新仕様を確定できなかったため、未確認の`works.update`ペイロードを送らない。
7. **チケット移行**: 352のID・依頼者・共有・本文を維持して変更できた場合のみ353、最後に返信済み351へ進む。EU/OPの参照、SI拒否、351の既存返信表示と返信権限を確認。移行のために再作成しない。
8. **自作サイトのブランド対応**: サーバー側の固定設定としてBrand Testを登録する設計とし、記事・チケットの一覧と詳細でブランドを検証する。URLから任意ブランドを指定させない。本人API認可、A/Bグループ、Workspace制約を維持する。新規作成を将来有効にするときはブランドと作成チケットの署名による出自確認を一緒に設計する。
9. **PLuG切替検証**: 別の検証画面で本人Rev認証、右下ボタン、PC/モバイル、ログアウト後401を確認。接続方法確定後、テスト会話1件のブランドを読み戻し、チケット変換時のブランド継承とOPからの閲覧・返信可否を別々に確認する。ブランド所属だけでOP Revが会話へ回答できるとは扱わない。
10. **本番切替**: 上記が合格してからSUPPORT側のPLuG設定のみ切り替える。飲食サイト等が使う共通設定は維持。サイト表示・記事認可・既存返信を再確認する。新規チケット作成、Dev認証/返信、メール通知検証は今回の切替に便乗して有効化しない。

## 復旧手順

- サイト設定・PLuGは切替前の値と直前デプロイへ戻す。
- 記事・チケットは保存した旧ブランドへ1件ずつ戻し、読み戻しと権限確認を行う。記事の`brand: null`は公式仕様にあるが、ticketやconversationの解除方法はそれぞれ確認してから行う。
- 作成したポータルや会話を自動削除しない。新規会話・変換チケットはIDを記録して別途判断する。

## セルフチェック結果・未確定事項

- [x] 正しい組織とブランドIDを画面で照合。
- [x] ポータル作成を実行せず、未作成の入口を確認。
- [x] Brand TestのAIエージェント一覧が空であることを確認。
- [x] 現行PLuGとコードにBrand Test指定がないことを照合。
- [x] 記事更新・会話作成/更新にbrandがあることを公式仕様で確認。
- [ ] 専用ポータル作成後のPLuG設定・接続方法。
- [ ] ticket型のブランド変更方法・解除方法と実行権限。
- [ ] ブランド変更によるRev権限への影響、AI検索の分離、会話からチケットへのブランド継承。

未確定項目は移行実施前の条件であり、検証済みとして扱わない。調査のみのためアプリテストは再実行していない。

## 参照

- [Brand Test管理画面](https://app.devrev.ai/kon-jp/settings/brands/don%3Acore%3Advrv-jp-1%3Adevo%2F6M2YuzjOnn%3Abrand%2F1)
- [記事更新API](https://developer.devrev.ai/beta/api-reference/articles/update-article): brandはstringまたはnull。
- [会話作成API](https://developer.devrev.ai/api-reference/conversations/create) / [会話更新API](https://developer.devrev.ai/api-reference/conversations/update): brand指定。
- [Work更新API](https://developer.devrev.ai/beta/api-reference/works/update): 型別スキーマの確認が必要。

## 2026-12-17: スターター除外承認後の結果・専用CX作成

- ユーザーの具体的な承認を受け、共有スターター347/342/341へ元条件AND専用setting/2以外という条件を適用。API必須のtype=starter_message_nudge、starter_message_nudge_type=nativeを指定し、返却条件を比較した。
- 除外後の新規CONV-219はBrand Test付き、EU本人、レストランAI未割当。OPを当該合成テスト会話だけへ参加させ、OP自身のAAT由来Revセッションで公開返信。EU側のリアルタイム受信を確認した。
- ユーザー指示で「Brand Test CXエージェント」ai_agent/43を新規作成。ブランドspace/KpFMnmon、記事のブランド条件を設定。レストランエージェントをコピーしていない。日本語ガイダンスはdocs/examples/brand-test-cx-guidance.md。
- 専用配備workflow/82を作成。Conversation Createdのbrand一致フィルター→Talk to Agent（専用43、external/customer_chat、Rev対象）。workflows.update-status activeで初期版82.1が公開された。直後の状態は非同期で遷移するため、再取得でactiveを確認。
- 新規チャットで「Brand Test CXエージェント」から「Brand Test専用の問い合わせ窓口です」という日本語応答を受信した。既存のレストラン用workflow/23はpausedのまま変更していない。
- 本番SUPPORT_CUSTOMER_PLUG_APP_IDは専用setting/2の公開integration keyへ登録済み。ランタイムはAATのみ。コード・デプロイの反映と本番UI検証は以下の後続記録で確定する。
- 再現手順: docs/support-brand-plug-runbook.md。内部APIの仕様依存、初回配備、共通スターター除外、日本語、本人surface認証、チェック項目と復旧を記載。
