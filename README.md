# 都立公園テニスコート空き通知

金曜19時以降と土日祝に新しい空きが出たら Discord(または Slack)に通知します。
ログインも自動予約もしません。

## 構成(すべて無料)
cron-job.org(5分おきに起動) → GitHub Actions → 予約サイトの空き一覧を取得 → 前回と比較 → Webhook で通知

## 手順
1. 通知先を作る
   - Discord: サーバーを作成 → チャンネルの編集 → 連携サービス → ウェブフック → URLをコピー
   - Slack の場合: Slack アプリで Incoming Webhooks を有効にして URL をコピー
2. GitHub で **Public** リポジトリを作り、次の2ファイルを置く
   - `check.py`
   - `.github/workflows/monitor.yml`(Add file → Create new file で、このパスを入力して中身を貼る)
3. Settings → Secrets and variables → Actions → New repository secret
   - 名前 `WEBHOOK_URL`、値は手順1のURL(コードには書かない)
4. Actions タブ → tennis-notify → Run workflow で「テスト通知だけ送る」にチェックして実行
5. もう一度チェックなしで実行し、ログに「対象の空き N 件」と出ることを確認
6. cron-job.org で5分おきのジョブを作成し、次のGitHub APIを呼び出す
   - URL: `https://api.github.com/repos/OWNER/REPO/actions/workflows/monitor.yml/dispatches` (`OWNER/REPO` は実際のリポジトリに置換)
   - Method: `POST`
   - Headers: `Accept: application/vnd.github+json`、`Authorization: Bearer <TOKEN>`、`X-GitHub-Api-Version: 2022-11-28`、`Content-Type: application/json`、`User-Agent: tennisNotify-cron-job`
   - Body: `{"ref":"main"}`
   - cron-job.org の間隔を5分に設定
7. GitHub の Settings → Developer settings で fine-grained personal access token を作成し、対象リポジトリだけを選び、Repository permissions の `Actions` を `Read and write` に設定。トークンはcron-job.orgのAuthorizationヘッダーに登録し、コードやREADMEには保存しない

cron-job.orgからの起動はGitHub Actionsの `workflow_dispatch` を使います。外部スケジューラーやGitHub APIの遅延・障害時に、厳密な5分間隔が保証されるものではありません。

初回は、その時点の対象の空きがすべて通知されます。

## 設定の変更
- 公園: `check.py` の `PARKS`
- 曜日と時間: `is_target`
- ハードコートは種目コードが別です(このコードは人工芝のみ)

## 注意
- 予約サイトは、プログラム等による短時間の過剰なアクセスには遮断などの対応をするとしています。
  実行間隔を短くしたり、公園を無闇に増やしたりしないでください。
- 取得に失敗し続ける場合は、止めて原因を確認してください(IP を変えるなどの回避はしない)。
- 画面内部の非公開 API を使うため、サイトの改修で動かなくなることがあります。
