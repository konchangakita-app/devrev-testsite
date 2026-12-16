# Brand Test専用PLuG 本番検証

検証日: 2026-12-17。対象: https://devrev-testsite.vercel.app/support/customer/

## 反映内容

- 実装コミット: `5901823`。
- 本番デプロイ: `dpl_4XGCPs2n3schBNiCXe5LSWGBBvQP`、READY、指定ドメインにalias済み。
- 専用PLuG: kon-jpのplug_setting/2、Brand Test（brand/1）。公開SDKキーをSUPPORT_CUSTOMER_PLUG_APP_IDへ設定。
- 専用ポータル: portal_preferences/1。ja-JPを公開・デフォルトに設定。英語も保持。
- 専用CX: ai_agent/43「Brand Test CXエージェント」、ブランドspace/KpFMnmon、配備workflow/82（active）。
- 既存setting/1と共通ポータルの接続は維持。既存スターター347/342/341のみ、承認された専用PLuG除外条件を追加した。

## 実動作

1. ローカルの同一JSとAAT本人セッションで、除外後のCONV-219を作成。Brand Test、EU本人、レストランAI未割当をAPI照合。
2. 当該合成テスト会話だけにOP Revを参加させ、本人短期セッションで公開返信。EU画面でSupport pilot Operatorの返信を受信。PATによるDev代理投稿ではない。
3. 専用CX配備後のCONV-220で日本語の専用窓口応答を確認。問い合わせ時に伝える内容を質問し、操作・エラー・発生日時の案内が返ることを確認。
4. 本番ページのEUログインで、専用アプリID、右下ランチャー、新規自由入力（予約選択肢なし）を確認。
5. 本番から作成したCONV-221で送信し、Brand Test CXエージェントの日本語応答を受信。APIでbrand/1、EU本人、owned_by_agent=ai_agent/43、url_contextが指定本番ページに一致することを確認。
6. ページ再読み込み後も専用アプリIDと会話履歴が維持されることを確認。
7. Portal管理画面で日本語デフォルト、有効な英語/日本語の2行を確認。

## 認証・既存条件の確認

- 本番EU/SI: セッション発行200、本人sub、5分程度の期限、no-store、CORSなし。
- 本番OP: カスタマーPLuGページ/セッション403。匿名は401、不正CSRFは403。
- 新規チケット作成の無効状態を維持。
- 共有スターターの保存済み旧式と更新後の式を、desktop_web/mobile_web/ios/androidかつ既存setting/1・他PLuGで評価比較し一致。専用setting/2だけfalseを確認。
- Python 125件、JavaScript 2件成功。git diff --check成功。
- PATは設定作業のみ。サイトにPATを追加せず、既存AATからsurface_id付き短期本人セッションを発行。

## 適用範囲・残る事項

- 専用PLuG設定のstatusはAPI上draftだが、日本語言語公開と本番SDKの送受信が動作している。statusだけで利用可否を判定しない。
- CXは問い合わせ案内用。A/B記事のブランド移行、記事検索の実認可、チケット作成、OPへの全新規会話の自動割当・OPチャット一覧UIは今回実装していない。
- B/内部記事の漏えいを評価する網羅的なAIテストは未実施。ブランド知識条件とガイダンスを設定したことを、検索認可の完全検証の代わりにしない。
- 今回の新しい本番送受信検証はPC。モバイルのSDK表示は従来実装で検証済みだが、今回の専用CXで実機モバイル送受信を再実施したとは扱わない。
- 過去のCONV-218には除外前のレストランAI応答が残る。新規会話の専用CX接続と区別する。

再現手順: [support-brand-plug-runbook.md](support-brand-plug-runbook.md)
