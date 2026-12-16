# 記事本文の表示・実API検証

実装・検証日: 2026-12-16（JST）。本番公開・機能有効化、DevRev記事・所属・共有への書き込みは行っていない。

## 取得・表示

既存のArticleReaderによるページ区分、記事閲覧グループ、Workspace、published、External/Internal、本人の記事取得の確認後に、本文を取得する。

1. 本人が受け取ったresource.artifactsから、対応する本文artifactを1件選ぶ。複数の候補は推測で選ばない。
2. 同じ本人資格情報でartifacts.getとartifacts.downloadを呼ぶ。Revはinternal、Devはpublicの経路。管理資格情報での代替取得は行わない。
3. resource.published_versionを両APIに明示し、取得したartifact ID・version・ファイル形式を照合する。versionがない場合、最新バージョンへ切り替えない。extracted_contentの配列は添付情報であり、本文文字列として連結したり、公開版を保証できない抽出ファイルへ切り替えたりしない。
4. 本人のdownload APIが返す303の署名URLだけを、別のHTTPクライアントで取得する。original_url・preview_url・元記事URLは取得に使わない。
5. devrev/rtのJSONを既知のノードだけでHTML化する。本文テキストはエスケープし、タグ・属性をそのまま採用しない。検索には表示用のプレーンテキストを使う。

対応: devrev/rtの段落・見出し・箇条書き・番号付きリスト・引用・コード・表・基本的な強調。text/plain・text/markdownはエスケープしたテキスト表示。Markdownの装飾変換は行わない。

画像・埋め込み・リンク先などの属性は採用せず、省略時は案内を表示する。PDF・Word・HTML・drdfv2の本文変換、添付ダウンロード機能は対象外。未対応形式・公開versionなし・本文用ホスト未設定では、本文を表示できない旨を表示する。

従来の文字列extracted_contentは引き続きエスケープ表示する。新たに取得した本文HTMLは、許可したタグとエスケープ済みテキストから生成したMarkupだけをテンプレートへ渡す。

## 取得先と上限

`SUPPORT_ARTICLE_BODY_DOWNLOAD_HOSTS` は既定空。確認できたホストだけをJSON配列で設定する。元記事リンクの `SUPPORT_ARTICLE_RESOURCE_HOSTS` とは独立している。

今回のテスト組織で確認した値:

```dotenv
SUPPORT_ARTICLE_BODY_DOWNLOAD_HOSTS=["devrev-artifacts-prod-apnortheast1.s3-accelerate.dualstack.amazonaws.com"]
```

設定ホストとの完全一致に加え、DevRevのS3 Accelerate Dualstack形式、HTTPS、標準ポート、userinfoなし、fragment・制御文字なしを検査する。別形式の配信ホストは今回対応していない。任意のWebサイトや社内アドレスを取得する設定には使えない。

- ストレージ用クライアントにはBearer・Cookieを引き継がず、環境プロキシも使わない。
- APIの303を受けた後、ストレージのリダイレクトには追従しない。署名URLをHTML・設定・セッションへ保存せず、本文取得コードでログ出力しない。HTTPクライアントの詳細ログは署名URLを含むため、本番で有効化しない運用とする。
- ファイル情報、Content-Length、ストリームの実サイズを確認し、最大256 KiB。Content-Lengthがなくても読み取り中に制限する。
- MIMEを照合し、圧縮されたHTTP応答は拒否する。UTF-8として読み、NULを含む本文を拒否する。
- 本文取得は10秒のHTTPタイムアウト。リッチテキストは深さ32、5,000ノード、100,000文字まで。
- 本文の403/404は記事詳細も404にし、本文検索では除外する。取得・形式エラーは一般的な502で返し、本文やURLをエラーへ含めない。
- 通常の一覧・ページの記事欄では本文ファイルを取得しない。詳細と検索時だけ取得する。応答は既存のno-storeを維持する。

## 実APIで確認したこと

組織kon-testtest-111、既存の架空SIer `revu/w6zSiuHw`、既存顧客A Workspace `revo/gRP4wCAE` を使った読み取り検証。

- ART-26の本人articles.getでresourceのdevrev/rt本文とpublished_versionを確認。
- 本人のpublic artifacts.getは200だったが、public artifacts.downloadは403。Rev本人のinternal経路ではgetが200、downloadが303となった。
- 公開version指定で取得したリッチテキストは、`article: {type: doc, content: [...]}` とartifactIdsを持つJSONだった。公開本文の取得・表示用HTML生成・本文検索に成功（プレーンテキスト109文字、表示用HTML154文字）。本文自体はログ・記録・合成データへ転記していない。
- ART-19でも同じ実装で公開済み本文を取得し、表示用HTMLを生成できた。
- 対照の既存内部ART-35は、同じRev本人のinternal/articles.getとinternal/artifacts.getがどちらも403。本文ダウンロードは行わなかった。

### 実APIを接続したHTTPページ確認

ローカルのFastAPI TestClientで、ART-26をA、ART-19をBとする**プロセス内だけのカタログ**を使用した。どちらもDevRev側では既存のCustomers向け記事。本人の記事・artifact・ストレージへのアクセスは実APIを使用した。

| 確認 | 結果 |
| --- | --- |
| 問い合わせページのA詳細 | 200、実本文の生成HTMLを含む |
| 回答ページのB詳細 | 200、実本文の生成HTMLを含む |
| 本文中の語句で問い合わせ側を検索 | 200、対象記事あり |
| 問い合わせページからB詳細を取得 | 404 |
| 別Workspaceを指定 | 404 |
| ページHTMLの署名URL・ストレージURL | 含まれない |
| Cache-Control | no-store |

ログイン依存はローカルテストだけで差し替え、テスト用ページ役割と担当Workspaceはプロセス内に設定した。実ログイン・本番の役割付与の再確認ではない。DevRev側のB専用公開先と所属解除の検証は[前回の専用A/B検証](support-articles-validation.md)を参照。

## 自動・ブラウザ確認

`.venv/bin/python -m unittest discover -s tests -p 'test_support*.py' -q`

99件成功（既存85件＋本文関連14件）。

- 公開versionと本人Bearerの明示、別artifact・別version・別組織の拒否。
- 許可外ホスト・HTTP・userinfo・非標準ポート・fragment・制御文字・リダイレクトの拒否。
- 巨大サイズ、長さ不明ストリーム、圧縮、MIME不一致、壊れたJSON・過剰な深さの拒否。
- スクリプトのエスケープ、危険なリンク属性・埋め込みの除外、プレーンテキストのHTML非実行。
- 記事や本文が拒否された場合、ダウンロード・本文表示・本文検索への代替取得がないこと。
- ページテンプレートでリッチ本文が表示され、通常の一覧では本文取得を省くこと。
- 初回のDev向けpublic artifact経路は模擬APIで確認。後続でDev本人資格情報方式の実認証・内部本文の実取得も確認した。[Dev検証記録](support-staff-validation.md)を参照。

ブラウザでは合成リッチテキストで見出し・段落・箇条書き・太字を確認。390px幅でページ幅も390px、本文幅約321pxとなり、横にはみ出さなかった。ブラウザ用の合成データと、上記の実API確認は区別している。

本番の本文用ホスト・記事設定の有効化は未実施。権限解除の反映時間、Devサービス委任認証、未対応本文形式は引き続き公開前の確認事項とする。

参考: [Get Artifact](https://developer.devrev.ai/api-reference/artifacts/get)、[Download Artifacts](https://developer.devrev.ai/api-reference/artifacts/download)、[Update Article（published_version）](https://developer.devrev.ai/beta/api-reference/articles/update-article)。Revのinternal経路は今回の実測であり、public APIと同じ正式契約を保証する記述ではない。
