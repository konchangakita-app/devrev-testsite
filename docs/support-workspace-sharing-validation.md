# Workspace指定・Rev共有・SIer代理問い合わせの検証

検証日: 2026-12-15（JST）。テスト組織 `kon-testtest-111` の架空データのみを使用。
[一次検証](support-rev-operator-validation.md)の続き。サイト実装・本番設定・デプロイは変更していない。

## 結論と採用候補

**Workspaceを明示したRev本人セッションと、チケットの個別／Revグループ共有を組み合わせると、問い合わせ者を変更せずRev本人名義で返信できた。** SIerは、エンドユーザー企業のAccount配下にWorkspaceを置き、同じRevを複数の支援先に関連付ける構成で継続返信できた。

これは実環境APIでの成立確認。標準ポータル・独自画面の完成や、本番で正式にサポートされるAPI契約の確定ではない。共有設定と本人によるチケット取得には内部APIを使ったため、公開APIだけで完結する構成は未確定。

構築候補は次の通り。

- エンドユーザー企業ごとにAccountを作り、その配下にサポート対象のWorkspaceを置く。
- SIerのRevはSIer自身のAccountにも関連付け、許可された支援先Workspaceへ追加する。
- 回答側のRevオペレーターは、対象Workspaceと対象Revグループに所属し、担当チケットだけを共有する。
- ログイン後に対象企業を選び、サーバーで支援／委託関係を確認したうえで、そのAccount・Workspaceの本人セッションを発行する。
- Ownerは社内Devで維持し、委託回答者はRevの共有対象として管理する。Reported byを回答権限のために変更しない。

グループ設計・URL・ロールの最終採用は、正式API経路と失効条件を確定してから行う。

追記: [標準画面の後続検証](support-portal-validation.md)でポータル・PLuGの一覧・詳細・返信を確認した。Rev公開返信後のneeds_response変化とメール未着の観測があり、通知・SLA上も運営側の回答として成立するかは未確定。

## テスト対象

実行識別子は `rev-operator-validation-20261215-c3a6a720`。

| 対象 | 識別子 | 内容 |
| --- | --- | --- |
| 個別共有用Rev | `REVU-DC3VqKdW` | 一次検証のオペレーター役 |
| グループ共有用Rev | `REVU-1HrBbFH4z` | 直接共有の効果と区別する別の架空ユーザー |
| Revグループ | `group/4` | 検証専用。グループ所属にはmember_rev_orgも指定 |
| SIerのRev | `REVU-w6zSiuHw` | SIer Accountと顧客A・BのWorkspaceに関連付け |
| 顧客A | Account `Z23vTYKr`／Workspace `gRP4wCAE` | 代理問い合わせ `TKT-116` |
| 顧客B | Account `db5ej3ZP`／Workspace `bUaTkxqH` | 代理問い合わせ `TKT-117` |
| SIer企業 | Account `6r44J6Cl` | SIer自身の所属企業 |
| Workspaceなしチケット | `TKT-115` | 一次検証との比較 |
| 内部記事 | `ART-39` | 架空のURL型記事。通知なし、Internal、Published |

架空ユーザーにメール・電話は設定していない。テスト用の外部コメント・内部メモ・オブジェクトは記録として残す。短命AAT／本人セッションを使用し、トークン本体は保存しない。

## 1. 共有設定の方法

対象組織からチケット用Viewer（`role/default170`、read）とEditor（`role/default415`、read/update）を取得した。公式アプリの実装を参照し、内部 `works.update` に次の構造で設定できることを確認した。

```json
{
  "id": "対象チケットのDON",
  "type": "ticket",
  "shared_with": {
    "set": [{ "member": "RevまたはグループのDON", "role": "対象組織のロールDON" }]
  }
}
```

`type=ticket` がない要求のinvalid_fieldは入力形式の問題として修正し、成功判定には使っていない。共有後は再取得して保存状態を確認し、Reported byがSIer本人のままであることも照合した。

公開 `works.update` はtypeを指定してもshared_withをinvalid_fieldとして拒否した。`/beta/works.update` は404。この結果は確認したURLの応答であり、他の正式経路が存在しないことを意味しない。object-members.listは今回の経路ではdashboard/groupしか受け付けず、チケット共有の判定には利用しなかった。

## 2. Workspaceによる結果の差

WorkspaceなしのTKT-115は、個別／グループViewer・Editorを保存してもRevの取得・返信が403だった。Editor共有を130秒以上維持し、新しいセッションで再確認しても同じだった。

顧客AのTKT-116では、対象Workspaceの所属を確認し、`auth-tokens.create` のrev_infoにuser_ref・account_ref・workspace_refを指定すると結果が変わった。セッションの主体は元のRev本人と照合した。

| 条件 | チケット取得 | 公開コメント投稿 |
| --- | --- | --- |
| Workspace所属のみ、共有なし | 403 | 403 |
| 個別Viewer共有＋Workspace指定 | 200 | 201、Rev本人名義 |
| 個別Editor共有＋Workspace指定 | 200 | 201、Rev本人名義 |
| 個別共有を解除 | 403 | 403 |
| Workspaceを指定し、所属RevグループへEditor共有 | 200 | 201、別のRev本人名義 |

取得は内部works.get、投稿は公開timeline-entries.create。**Viewerでも公開コメントを投稿できたため、Viewerを「返信禁止」と扱わない。** ステータス更新・担当変更・グループViewerのWorkspace指定条件は未検証。

認証APIは指定されたAccount／Workspaceへの関連付けも行い得る。ブラウザから受け取った参照値をそのままトークン発行へ渡さず、サーバーが既存の支援関係と所属を先に確認する必要がある。

## 3. SIerの複数顧客への代理問い合わせ

SIerのRevを顧客A・B双方のWorkspaceに関連付け、所属一覧を再取得して確認した。顧客企業・Workspaceを指定し、Reported byをSIer本人としたチケットをDev側の資格情報で作成できた（A=TKT-116、B=TKT-117）。Rev本人による公開works.createは403だった。

| SIerセッション | 対象チケット | 内部取得／公開返信 |
| --- | --- | --- |
| Workspace未指定 | A・B | 403／403 |
| AのAccount・Workspace指定 | A | 200／201、SIer本人名義 |
| AのAccount・Workspace指定 | B | 403／403 |
| BのAccount・Workspace指定 | A | 403／403 |
| BのAccount・Workspace指定 | B | 200／201、同じSIer本人名義 |

サーバー起票とSIer本人の継続返信を区別する。エンドユーザー本人への代理起票分共有、他のSIer担当者への共有、権限のないWorkspaceを選んだ認証要求、標準ポータルでの切替・起票は未検証。

## 4. 内部情報の境界

TKT-116に架空の内部メモをDevで作成した。個別Viewer・個別Editor・グループEditorのRevで内部timeline-entries.listを呼び、内部メモが返らないことを確認した。同じ内部メモのIDを直接指定した内部timeline-entries.getも403だった。

内部記事ART-39はDevで取得200、Workspace指定のオペレーターRevでは公開／内部articles.getとも403。これはURL型の内部記事レコード1件の直接取得確認に限る。ネイティブ記事本文・添付・検索・AI回答、記事A／Bのグループ公開は未検証。

## 5. 権限解除と残る検証

個別共有解除後は同じ本人セッションで取得・返信が403に戻った。一方、Revグループの所属削除直後は取得200・返信201が継続した。グループメンバー一覧から削除済みであることを確認した後も、一時的に取得200だった。

グループへのチケット共有を維持したまま130秒待ち、削除前から保持したセッションと新規セッションで再試験すると、両方で取得・返信が403になった。今回の観測は「直後は許可、130秒後は拒否」であり、反映の最大時間や原因となるキャッシュを確定するものではない。即時失効を前提にしない。

独自画面では、サーバー側でも毎回、有効な委託・支援関係を確認する設計が必要。アプリのアクセス停止だけで、発行済みRevセッションや標準ポータルの権限も同時に失効したとは扱わない。

検証終了時にTKT-115・116・117の共有が空であること、専用グループのメンバーが空であること、オペレーター2名に追加した顧客AのAccount／Workspace関連付けが解除済みであることを再取得確認した。Reported byは元の顧客役／SIerのまま。SIerの検証用所属と架空チケット・記事は再検証用に残した。TKT-116のコメントをDevで再取得し、成功時の実投稿者が各Rev本人であることを照合した。初回の関連付け削除の形式エラーは修正し、最終的な204応答と所属一覧で解除を確認した。

次の実装判断に必要な確認事項:

1. 内部APIに依存した共有設定・一覧／詳細取得について、正式利用可能な経路を確定する。
2. 標準ポータルと独自回答画面での表示、通知、SLA・回答者の扱いを確認する。
3. オペレーターに必要な状態更新と、許可しない編集の範囲を決める。
4. 記事A／B／内部の本文・添付・検索・AI回答まで境界を確認する。
5. グループ・Workspace・契約失効時の反映時間とアクセス停止手順を確定する。

## 参考

- [計画書](support-access-plan.md)
- [Rev一次検証](support-rev-operator-validation.md)
- [公式ユーザー認証とWorkspace指定](https://developer.devrev.ai/sdks/web/user-identity)
- [公式Workspace作成API](https://developer.devrev.ai/api-reference/rev-orgs/create)
- [公式アプリの共有要求実装](https://github.com/devrev/devrev-web/blob/7aae8d9d0ef0874185eed5bccc4daf30ba8d58c7/libs/shared-with/shared/feature/src/components/share-entity-extension/work-shared-with-hooks.ts)

ソースの仕様は調査の参考とし、対象組織の実測結果と区別する。拒否の原因となったサーバー内部の判定層は未特定。
