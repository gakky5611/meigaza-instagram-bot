"""Send one approved draft to Buffer using a Cloudinary-hosted file."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
from urllib.request import Request, urlopen

JST = timezone(timedelta(hours=9))
MUTATION = """
mutation Schedule($input: CreatePostInput!) {
  createPost(input: $input) {
    __typename
    ... on PostActionSuccess { post { id dueAt } }
    ... on MutationError { message }
  }
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path)
    parser.add_argument("--format", choices=("reel", "post"), required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--draft-only", action="store_true", help="Bufferに通知投稿用の下書きを作る")
    action.add_argument("--at", help="日時（日本時間、例 2026-11-27T19:00）")
    parser.add_argument("--confirm", action="store_true", help="素材を公開URLに配置し、投稿を予約する")
    args = parser.parse_args()
    meta = json.loads((args.draft / "screening.json").read_text(encoding="utf-8"))
    caption = (args.draft / "caption.txt").read_text(encoding="utf-8-sig")
    due = None
    if args.at:
        due = datetime.fromisoformat(args.at)
        due = due.replace(tzinfo=JST) if due.tzinfo is None else due.astimezone(JST)
        first = min((datetime.fromisoformat(item) for item in meta["screenings"]), default=None)
        if due <= datetime.now(JST) or (first is not None and due >= first):
            parser.error("公開日時は現在より後、素材に記載された上映開始時刻より前にしてください")
    is_reel = args.format == "reel"
    kind, file = ("video", "reel.mp4") if is_reel else ("image", "card.jpg")
    asset = (args.draft / file).resolve(strict=True)
    destination = f"{due:%Y-%m-%d %H:%M} JST" if due else "Bufferの下書き"
    print(f"{meta['theater']} / {meta['title']} / {args.format} / {destination}")
    if not args.confirm:
        return

    api_key = os.environ["BUFFER_API_KEY"]
    channel = os.environ["BUFFER_CHANNEL_ID"]
    cloud = os.environ["CLOUDINARY_CLOUD_NAME"]
    cloud_credentials = os.environ["CLOUDINARY_API_KEY"] + ":" + os.environ["CLOUDINARY_API_SECRET"]
    marker = args.draft / f"{args.format}-buffer.json"
    try:
        with marker.open("x", encoding="utf-8") as receipt:
            json.dump({"status": "pending", "due": due.isoformat() if due else None}, receipt)
    except FileExistsError:
        parser.error(f"{marker} が存在します。Bufferの予約状況を確認してください")

    # Supply credentials through stdin, so they are absent from the curl command line.
    curl_config = 'user = ' + json.dumps(cloud_credentials) + "\n"
    curl = "curl.exe" if os.name == "nt" else "curl"
    command = [curl, "--config", "-", "--fail", "--silent", "--show-error", "--max-time", "60",
               "--form", f"file=@{asset}", f"https://api.cloudinary.com/v1_1/{cloud}/{kind}/upload"]
    uploaded = json.loads(subprocess.run(command, input=curl_config, text=True,
                                        capture_output=True, check=True).stdout)
    variables = {
        "input": {
            "channelId": channel, "text": caption,
            "schedulingType": "notification" if args.draft_only else "automatic",
            "mode": "addToQueue" if args.draft_only else "customScheduled",
            "assets": [{kind: {"url": uploaded["secure_url"]}}],
            "metadata": {"instagram": {"type": args.format, "shouldShareToFeed": True}},
        }
    }
    if args.draft_only:
        variables["input"]["saveToDraft"] = True
    else:
        variables["input"]["dueAt"] = due.astimezone(timezone.utc).isoformat()
    request = Request("https://api.buffer.com", method="POST",
                      data=json.dumps({"query": MUTATION, "variables": variables}).encode(),
                      headers={"Authorization": "Bearer " + api_key, "Content-Type": "application/json"})
    with urlopen(request, timeout=30) as response:
        result = json.load(response)
    post = (result.get("data") or {}).get("createPost") or {}
    if post.get("__typename") != "PostActionSuccess":
        raise RuntimeError(post.get("message") or result.get("errors") or "Bufferの画面で予約状況を確認してください")
    marker.write_text(json.dumps(post["post"], indent=2), encoding="utf-8")
    print(f"Buffer ID {post['post']['id']}")


if __name__ == "__main__":
    main()
