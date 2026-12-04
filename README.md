# 東京の名画座 Instagramボット

早稲田松竹と新文芸坐の公式サイトから今後の上映を探し、投稿下書きを作ります。最も早い上映開始が生成時点の12時間後以降になるよう、今後8日間から1本を選びます。上映が見つからない場合や取得に失敗した場合は、処理を中断します。

## Windowsで下書きを作る

Python 3.12以降を入れ、ZIPを展開して、そのフォルダーでPowerShellを開きます。日本語フォントはWindowsのBIZ UDゴシックを使います。Ubuntuでは fonts-noto-cjk をインストールしてください。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python bot.py --notes notes.json
```

出力は drafts に保存されます。caption.txt が本文、card.jpg が4:5の投稿画像、reel.mp4 が15秒・9:16のリールです。screening.json に劇場公式サイトと取得した上映日時を記録します。作品紹介や実際の鑑賞メモがある場合は、notes.json に作品名をキーとして intro や review を記入してください。reel に短い一文を入れると作品紹介の画面に表示されます。source には紹介文の出典URLを記入できます。メモなしの場合は確認できた作品情報から紹介を作ります。画像を設定した作品はテーマに沿ったイメージ画像と文字で描画します。

## GitHubで週1回、自動生成する

1. ZIPを展開し、隠しフォルダー .github を含めてGitHubリポジトリに置きます。
2. Actions の「Weekly Instagram draft」から「Run workflow」で試せます。定期実行は毎週金曜10:24（日本時間）です。GitHub側の混雑により開始が遅れる場合があります。
3. 実行結果の Artifacts にある instagram-draft を取得し、掲載内容と公式サイトの上映時刻を確認します。

## 確認した画像やリールを予約する

一番簡単なのは、Instagramのクリエイターまたはビジネスアカウントを [Buffer](https://buffer.com/pricing) に連携し、Bufferの画面から card.jpg または reel.mp4 をアップロードして予約する方法です。この方法ならCloudinaryは不要です。上映日時が変更されることもあるため、予約前に劇場サイトを確認してください。

コマンドで予約する場合は、[Buffer API](https://developers.buffer.com/guides/getting-started.html) と [Cloudinary](https://cloudinary.com/pricing) の無料アカウントを設定します。Bufferで対象InstagramのチャンネルIDを調べ、以下を環境変数として設定します。キーはGitHubリポジトリやチャットに貼り付けないでください。

- BUFFER_API_KEY
- BUFFER_CHANNEL_ID
- CLOUDINARY_CLOUD_NAME
- CLOUDINARY_API_KEY
- CLOUDINARY_API_SECRET

Pythonとcurlが使える端末で、上映前の日時を日本時間で指定します。下の日時は書式の例です。

```powershell
python schedule.py drafts --format reel --at 2026-11-27T19:00
```

表示内容を確認してから、同じコマンドに --confirm を付けるとCloudinaryへのアップロードとBufferへの予約を実行します。静止画には --format post を使います。Cloudinary上の素材は公開完了まで保持し、その後は管理画面から削除できます。通信エラー時は送信済みの可能性があるため、Bufferの予約一覧を確認してから、必要に応じてフォルダー内の reel-buffer.json または post-buffer.json を削除して再試行してください。


## 好きなタイミングで作品を指定する

GitHub Actions の「Weekly Instagram draft」→「Run workflow」で作品名、生成する素材、上映情報を省くか、音楽を付けずに出力するかを選べます。PCからも実行できます。次は上映日時を載せず、『あるじ』の投稿文・画像・BGM付きリールを生成する例です。

```powershell
.\.venv\Scripts\python bot.py --notes notes.json --title あるじ --feature --out drafts/aruji
```

投稿文、画像、リールだけを作る場合は `--format caption`、`--format card`、`--format reel` を指定します。今後の上映情報を入れる場合は `--feature` を外します。別の投稿と混ざらないように、生成ごとに `--out` で別のフォルダーを指定できます。notes.json の analysis は投稿文、hook・reel・question はリールに入ります。画像は artwork または `--artwork` で選べます。『あるじ』には生成したイメージ画像とオリジナルBGMを同梱しています。

## 未登録の作品で考察とテーマ画像を生成する

文章は [Gemini 3.1 Flash-Lite の無料枠](https://ai.google.dev/gemini-api/docs/pricing)を使えます。画像は [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/platform/pricing/) の Workers Free で FLUX.1 [schnell] を使います。各サービスで無料プランを選び、PCで環境変数を設定するか、GitHub Actionsの設定に登録します。GitHubでは GEMINI_API_KEY と CLOUDFLARE_API_TOKEN を Secrets、CLOUDFLARE_ACCOUNT_ID を Variables にします。Cloudflareのトークンには対象アカウントの Workers AI を実行できる権限を設定します。

新しい作品を上映日時なしで作るときは、作品名・公式あらすじなどの確認資料とともに `--ai --generate-art --feature` を指定します。実際の公開前に作品情報と考察をご確認ください。

```powershell
.\.venv\Scripts\python bot.py --title "作品名" --feature --facts "公式あらすじなどの要点" --ai --generate-art --silent --out drafts/new-film
```

## Instagramのライブラリからリール用楽曲を選ぶ

1. InstagramのクリエイターまたはビジネスアカウントをFacebookページにリンクし、BufferをFacebook経由で接続します。すでにInstagramログイン経由で接続済みなら、Bufferの画面から連携を更新できます。
2. 生成時に `--silent` を選び、無音の reel.mp4 をBufferの投稿作成画面にアップロードします。
3. 投稿タイプを Reel にし、Add Music でアカウントに表示される曲を選んで Automatic で予約します。曲の使用区間を指定したい場合は Instagram アプリ側で編集します。

この手順の楽曲選択はBufferの画面で行います。予約コマンドで使う場合は、`--audio` で自作・使用許諾済みの音源を付けた動画を生成するか、同梱BGMを利用します。アカウントに曲が表示されない場合は、Instagramアプリで楽曲を追加して仕上げる方法もあります。

公式手順は [Bufferの音楽設定](https://support.buffer.com/en-us/articles/adding-music-stickers-and-other-effects-to-instagram-and-tiktok-posts-G5QrWfQL4k) と [Facebook経由の接続](https://support.buffer.com/articles/connecting-your-instagram-account-to-buffer-n9Ad6veXsu) を参照してください。


## Windowsで画面から生成する

Python環境を作成済みなら、フォルダー内の launch-studio.cmd をダブルクリックします。作品名と出力形式を選び、「生成する」を押すと、完了後に保存先を開けます。初期表示は「上映案内」で、作品名が空欄なら公式上映予定から選びます。生成結果は drafts の下の個別フォルダーに保存されます。

掲載期間中の時刻を入れる場合は「上映案内」を選び、作品名を空欄にすると候補を自動選択します。テーマ画像とBGMは、収録済みの作品では自動で入り、ファイルからも選べます。「無音で出力」を選ぶと、Instagram側で曲を付けるためのリールになります。外部AIのチェック項目を使う場合は、前の節の環境変数を設定したPowerShellから `.\.venv\Scripts\python studio.py` を実行します。


## GeminiとCloudflareを1回だけ実際に試す

1. Google AI StudioのAPI KeysでGemini APIキーを作ります。Chatで利用しているGeminiアカウントとは別にAPIキーが必要です。無料枠で試す場合は無料のAPIプロジェクトを選びます。
2. Cloudflare Workers Freeを選び、Workers AIの Use REST API から Create a Workers AI API Token を実行します。同じ画面の Account ID を控えます。
3. このフォルダーでPowerShellを開き、次のコマンドを実行します。キーやトークンは画面に表示されず、この実行のプロセス内だけで使われます。

```powershell
.\.venv\Scripts\python.exe .\test-live-ai.py
```

作品名を省略すると公式上映予定から1本を選びます。作品を指定する場合は --title "作品名" を付けます。上映日時を載せない場合は --feature --facts "公式あらすじの要点" を加えます。--format caption はGeminiだけで投稿文を生成します。既定ではGeminiとCloudflareを使い、投稿文・画像・無音リールを drafts 内に作ります。Instagramの投稿・予約操作はありません。

Facebookページを使わない場合は、Bufferのプロアカウント接続をInstagramログインで設定し、無音リールを Notify Me で準備します。通知からInstagramアプリを開き、楽曲を選んで投稿します。Buffer内の Add Music はFacebookページ経由の接続が必要です。


## 定期実行でAIを使う・Bufferに下書きを送る

GitHubの Settings → Secrets and variables → Actions で、必要な接続情報を設定します。定期実行には Variables の USE_GEMINI と USE_CLOUDFLARE_ART をそれぞれ true にします。画像生成だけを使う場合は、対象作品の notes.json に image_prompt が必要です。

Bufferに無音リールと本文を送る場合は、InstagramをBufferに直接接続した上で、Variables に BUFFER_CHANNEL_ID と CLOUDINARY_CLOUD_NAME、Secrets に BUFFER_API_KEY、CLOUDINARY_API_KEY、CLOUDINARY_API_SECRET を設定します。定期実行では Variable の BUFFER_DRAFT を true、手動実行では buffer_draft にチェックを入れ、出力形式を all にします。生成した素材はGitHub ActionsのArtifactsにも残ります。

初回は手動の Run workflow で確認できます。Bufferには通知投稿用の下書きとして保存されます。Bufferで内容を確認して Notify Me の日時を設定し、通知からInstagramアプリで楽曲を付けて投稿します。Cloudinaryの素材URLは公開完了まで保持してください。同じ実行を再試行する前に、Bufferに同じ下書きがすでに作成されていないか確認してください。

PCで生成済みの素材を送る場合も、同じ設定名を環境変数として使います。

```powershell
.\.venv\Scripts\python.exe .\schedule.py .\drafts\対象フォルダー --format reel --draft-only --confirm
```

## 作品を自動で探し、生成に引き継ぐ

test-live-ai.py を引数なしで実行すると、2館の上映予定から未登録作品を優先して選び、取得した作品情報をそのままGeminiとCloudflareに渡します。実行前の作品名やあらすじの入力は不要です。公式上映表で確認できる情報が製作年や監督などに限られる場合、その範囲で生成します。

候補だけ先に選び、内容を確認してから生成する場合は、次の2コマンドを使います。1つ目にAIの認証情報は不要です。

```powershell
.\.venv\Scripts\python.exe .\test-live-ai.py --discover-only --out .\drafts\next
.\.venv\Scripts\python.exe .\test-live-ai.py --from-draft .\drafts\next
```

candidate.json には作品名、劇場、作品情報、出典、確認できた上映日時が入ります。--from-draft は候補JSONそのものも受け取れます。従来の下書きフォルダーは screening.json と caption.txt から引き継げます。上映終了後に紹介するなら --feature を追加し、上映日時を載せない作品特集にします。
