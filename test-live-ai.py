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
    parser.add_argument("--title", help="省略すると公式上映予定から自動選択")
    parser.add_argument("--feature", action="store_true", help="上映日時を載せない作品特集")
    parser.add_argument("--facts", help="公式あらすじや確認済みの作品情報")
    parser.add_argument("--format", choices=("all", "caption", "card", "reel"), default="all")
    args = parser.parse_args()
    if args.feature and not args.title:
        parser.error("--feature には --title が必要です")
    keys = ["GEMINI_API_KEY"]
    if args.format != "caption":
        keys += ["CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"]
    env = os.environ.copy()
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
    if args.format != "caption" and not re.fullmatch(r"[0-9a-fA-F]{32}", env["CLOUDFLARE_ACCOUNT_ID"]):
        sys.exit("Cloudflare Account IDは32桁の16進数です。ダッシュボードの値を確認してください。")
    output = ROOT / "drafts" / f"{datetime.now():%Y%m%d-%H%M%S-%f}-live-ai"
    command = [
        sys.executable, str(ROOT / "bot.py"), "--notes", str(ROOT / "notes.json"),
        "--ai", "--silent", "--format", args.format, "--out", str(output),
    ]
    if args.format != "caption":
        command.append("--generate-art")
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
