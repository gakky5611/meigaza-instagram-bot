"""Run one Gemini → Cloudflare → draft test with process-local credentials."""
from datetime import datetime
from getpass import getpass
import os
from pathlib import Path
import re
import subprocess
import sys
import warnings

ROOT = Path(__file__).resolve().parent
FACTS = (
    "1925年のデンマーク映画。監督はカール・テオドア・ドライヤー。"
    "家事と育児を担うイダに夫ヴィクトルは不平をこぼす。"
    "夫の態度を見かねた家の手伝いのマッスがイダを実家へ帰す。"
)


def main():
    env = os.environ.copy()
    print("入力内容は画面に表示されません。無料プランの認証情報を使ってください。")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            for name in ("GEMINI_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"):
                if not env.get(name):
                    env[name] = getpass(f"{name}: ").strip()
                if not env[name]:
                    sys.exit(f"{name} が入力されなかったため中止しました。")
    except Warning:
        sys.exit("入力を隠せるPowerShellまたはWindows Terminalから実行してください。")
    if not re.fullmatch(r"[0-9a-fA-F]{32}", env["CLOUDFLARE_ACCOUNT_ID"]):
        sys.exit("Cloudflare Account IDは32桁の16進数です。ダッシュボードの値を確認してください。")
    output = ROOT / "drafts" / f"{datetime.now():%Y%m%d-%H%M%S-%f}-live-ai"
    command = [
        sys.executable, str(ROOT / "bot.py"), "--notes", str(ROOT / "notes.json"),
        "--title", "あるじ", "--facts", FACTS, "--feature", "--ai", "--generate-art",
        "--silent", "--out", str(output),
    ]
    result = subprocess.run(command, cwd=ROOT, env=env, check=False)
    if result.returncode:
        sys.exit(result.returncode)
    print(f"投稿文、テーマ画像、無音リールを保存しました。\n{output}")


if __name__ == "__main__":
    main()
