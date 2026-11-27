# 東京の名画座 Instagramボット

早稲田松竹と新文芸坐の公式サイトから今後の上映を探し、投稿下書きを作ります。最も早い上映開始が生成時点の12時間後以降になるよう、今後8日間から1本を選びます。上映が見つからない場合や取得に失敗した場合は、処理を中断します。

## Windowsで下書きを作る

Python 3.12以降を入れ、ZIPを展開して、そのフォルダーでPowerShellを開きます。日本語フォントはWindowsのBIZ UDゴシックを使います。Ubuntuでは fonts-noto-cjk をインストールしてください。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python bot.py --notes notes.json
```

出力は drafts に保存されます。caption.txt が本文、card.jpg が4:5の投稿画像、reel.mp4 が15秒・9:16の無音リールです。screening.json に劇場公式サイトと取得した上映日時を記録します。作品紹介や実際の鑑賞メモがある場合は、notes.json に作品名をキーとして intro や review を記入してください。reel に短い一文を入れると作品紹介の画面に表示されます。source には紹介文の出典URLを記入できます。メモなしの場合は確認できた作品情報から紹介を作ります。映画の場面写真や本編映像は使わず、文字と図形で描画します。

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

