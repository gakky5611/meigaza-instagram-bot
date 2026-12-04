"""Run one Gemini → Cloudflare → draft test with process-local credentials."""
import argparse
from datetime import datetime
from getpass import getpass
import os
from pathlib import Path
import re
import subprocess
import sys
import warnings

ROOT = Path(__file__).resolve().parent
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--title", help="省略すると公式上映予定から自動選択")
    selection.add_argument("--from-draft", type=Path, help="候補JSON、または既存の下書きフォルダー")
    parser.add_argument("--discover-only", action="store_true", help="候補だけを保存する（APIキー不要）")
    parser.add_argument("--out", type=Path, help="保存先")
    parser.add_argument("--feature", action="store_true", help="上映日時を載せない作品特集")
    parser.add_argument("--facts", help="公式あらすじや確認済みの作品情報")
    parser.add_argument("--format", choices=("all", "caption", "card", "reel"), default="all")
    args = parser.parse_args()
    if args.feature and not (args.title or args.from_draft):
        parser.error("--feature には --title または --from-draft が必要です")
    keys = [] if args.discover_only else ["GEMINI_API_KEY"]
    if not args.discover_only and args.format != "caption":
        keys += ["CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"]
    env = os.environ.copy()
    if keys:
        print("入力内容は画面に表示されません。無料プランの認証情報を使ってください。")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            for name in keys:
                if not env.get(name):
                    env[name] = getpass(f"{name}: ").strip()
                if not env[name]:
                    sys.exit(f"{name} が入力されなかったため中止しました。")
    except Warning:
        sys.exit("入力を隠せるPowerShellまたはWindows Terminalから実行してください。")
    if "CLOUDFLARE_ACCOUNT_ID" in keys and not re.fullmatch(r"[0-9a-fA-F]{32}", env["CLOUDFLARE_ACCOUNT_ID"]):
        sys.exit("Cloudflare Account IDは32桁の16進数です。ダッシュボードの値を確認してください。")
    output = args.out.resolve() if args.out else ROOT / "drafts" / f"{datetime.now():%Y%m%d-%H%M%S-%f}-live-ai"
    command = [
        sys.executable, str(ROOT / "bot.py"), "--notes", str(ROOT / "notes.json"),
        "--silent", "--format", args.format, "--out", str(output),
    ]
    if args.discover_only:
        command.append("--discover-only")
    else:
        command.append("--ai")
        if args.format != "caption":
            command.append("--generate-art")
    if args.from_draft:
        command.extend(("--from-draft", str(args.from_draft.resolve())))
    if args.feature:
        command.append("--feature")
    if args.title:
        command.extend(("--title", args.title))
    if args.facts:
        command.extend(("--facts", args.facts))
    result = subprocess.run(command, cwd=ROOT, env=env, check=False)
    if result.returncode:
        sys.exit(result.returncode)
    print(f"生成した素材を保存しました。\n{output}")


if __name__ == "__main__":
    main()
