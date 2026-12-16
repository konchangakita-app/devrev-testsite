# kon-jp 新規起票・OP自動共有の準備状態

2026-12-16（JST）。新規チケットを顧客画面から作成し、担当OPへ自動共有して回答できる実装を準備した。自動テスト119件成功。**本番の新規起票は有効化していない。**

## 実装済み

- 依頼者はログイン中のEU／SI本人に固定。Part・Owner・Account・Workspaceもサーバー設定から決定する。
- サイト起票の外部参照にHMAC署名を付け、送信ID・依頼者・Account・Workspace・Part・Owner・担当OPグループ・ロールを結び付ける。
- 設定済みWorkspaceのOPグループだけへチケットEditor共有を追加し、保存後に読み返す。既存の別共有は保持する。
- 共有失敗時は同じ送信IDで再送して共有を修復し、チケットを重複作成しない。
- 署名・作成主体・現在の共有とWorkspaceが確認できる新規チケットだけ、チケットIDの手動追加なしでOP回答と本人追加返信を許可する。
- 署名のない従来チケットには自動許可を与えない。TKT-351の既存許可、TKT-352/353の閲覧だけの設定は維持する。

## 本番で未実施

新規起票用のCUSTOMER_CREATE_TOKEN、署名鍵、Part・Owner・OPグループの自動ルーティング設定は未登録。個人PATを本番へ保存する構成スクリプトが、実行前の自動承認レビューで拒否されたため、そのスクリプトは実行していない。

拒否理由は、既存の「個人PATを本番に使わない」という方針との衝突と、広い権限の資格情報を本番に常設するリスク。ユーザーからもPAT不使用とDev返信の保留が確定したため、PATを保存・利用する経路は採用しない。

## 確認した認証経路

| 経路 | 結果 |
| --- | --- |
| 既存サービス117の短命aat:act-as / pat:act-as | 発行403 |
| APIでの専用PAT発行・スコープ指定 | 確認した要求形式では400。トークン未発行 |
| EU本人の5分Revセッションでinternal/works.create | 403。チケット未作成 |
| 個人PATの本番保存 | 自動承認レビューにより実行前に拒否 |

上記は確認した要求・組織の結果であり、DevRevが提供するすべてのサービス認証経路を否定するものではない。[認証方式](https://developer.devrev.ai/about/authentication)・[スコープ](https://developer.devrev.ai/snapin-development/references/scopes)・[トークン発行](https://developer.devrev.ai/api-reference/auth-tokens/create)を後続構成の参照とする。

## 有効化後に行う実確認

書き込み資格情報を確定した後、初期Workspace・Part・Owner・署名鍵・REV_Operatorsへのルーティングを設定して有効化する。カスタマーの実フォームから合成チケット1件を作り、再送で重複しないこと、OPの一覧・詳細・回答、カスタマー側への回答表示、無関係なSIの拒否、既存TKT-352/353が回答不可のままであることを確認する。

ユーザー方針はPAT不使用、Devユーザーによる返信は保留。起票専用のサービス主体だけを許可するようcan_createを制限し、Dev主体の資格情報では有効化できないことをテストした。既存のTKT-351のOP（Rev）とカスタマーの双方向返信は利用可能なまま。

PAT不要の候補は、権限スコープ付きSnap-inのサービスアカウントによる起票・共有。プラットフォームが関数呼び出し時に渡すservice_account_tokenを使用する構成を検討する。実環境でのインストール・必要スコープ・Webサイトからの安全な呼び出しは未確認であり、有効化済みとは扱わない。参照: [Snap-inスコープ](https://developer.devrev.ai/snapin-development/references/scopes)、[関数呼び出し時のサービス資格情報](https://developer.devrev.ai/snapin-development/references/function-invocation)。

既存kon-jp CLIプロファイルは期限切れPATだった。種別・期限だけをメモリ内で確認し、その資格情報をAPIには使用していない。PATを発行しない管理者ログインが、サービス認証の設定を進めるための前提となる。

## 優先順位の変更

ユーザー指定により、新規起票用サービス認証の準備を一時停止し、EUお問い合わせページのPLuG設置を優先した。開始していたPAT発行なしのCLIログイン待機も停止した。新規起票は無効のまま。[PLuG検証](support-customer-plug-validation.md)を参照。
