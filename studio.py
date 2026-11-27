"""Windows interface for preparing Instagram drafts."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
FORMATS = {"すべて": "all", "投稿文のみ": "caption", "投稿画像のみ": "card", "15秒リールのみ": "reel"}


def build_command(title, feature, output_format, artwork, audio, silent, ai, generate_art, facts, out):
    command = [sys.executable, str(ROOT / "bot.py"), "--notes", str(ROOT / "notes.json"),
               "--format", FORMATS[output_format], "--out", str(out)]
    for option, value in (("--title", title), ("--artwork", artwork), ("--audio", audio), ("--facts", facts)):
        if value:
            command.extend((option, value))
    for option, enabled in (("--feature", feature), ("--silent", silent), ("--ai", ai), ("--generate-art", generate_art)):
        if enabled:
            command.append(option)
    return command


class DraftWindow:
    def __init__(self, window):
        self.window = window
        self.process = None
        self.output = None
        self.log = None
        window.title("東京の名画座｜投稿素材を作る")
        window.minsize(660, 610)
        panel = ttk.Frame(window, padding=22)
        panel.pack(fill="both", expand=True)
        panel.columnconfigure(1, weight=1)
        notes = json.loads((ROOT / "notes.json").read_text(encoding="utf-8-sig"))
        self.title = tk.StringVar(value=next(iter(notes), ""))
        self.format = tk.StringVar(value="すべて")
        self.mode = tk.StringVar(value="作品特集")
        self.artwork = tk.StringVar()
        self.audio = tk.StringVar()
        self.silent = tk.BooleanVar()
        self.ai = tk.BooleanVar()
        self.generate_art = tk.BooleanVar()

        ttk.Label(panel, text="投稿素材を作る", font=("Yu Gothic UI", 20, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 16))
        for row, label, variable, values, state in (
            (1, "作品名", self.title, tuple(notes), "normal"),
            (2, "投稿の種類", self.mode, ("作品特集", "上映案内"), "readonly"),
            (3, "出力", self.format, tuple(FORMATS), "readonly"),
        ):
            ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", pady=5)
            ttk.Combobox(panel, textvariable=variable, values=values, state=state).grid(
                row=row, column=1, columnspan=2, sticky="ew", padx=(12, 0), pady=5)
        for row, label, variable, patterns in (
            (4, "背景画像", self.artwork, "*.jpg *.jpeg *.png *.webp"),
            (5, "BGMファイル", self.audio, "*.mp3 *.m4a *.wav *.flac *.ogg"),
        ):
            ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", pady=5)
            ttk.Entry(panel, textvariable=variable).grid(row=row, column=1, sticky="ew", padx=12, pady=5)
            ttk.Button(panel, text="選ぶ", command=lambda v=variable, p=patterns: self.choose_file(v, p)).grid(
                row=row, column=2, pady=5)
        options = ttk.Frame(panel)
        options.grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Checkbutton(options, text="無音で出力（Instagramで曲を追加）", variable=self.silent).pack(anchor="w")
        ttk.Checkbutton(options, text="Geminiで考察を下書き", variable=self.ai).pack(anchor="w")
        ttk.Checkbutton(options, text="Cloudflareで画像を生成", variable=self.generate_art).pack(anchor="w")
        ttk.Label(panel, text="AI用の資料（公式あらすじなど）").grid(
            row=7, column=0, columnspan=3, sticky="w", pady=(12, 4))
        self.facts = tk.Text(panel, height=4, wrap="word", font=("Yu Gothic UI", 10))
        self.facts.grid(row=8, column=0, columnspan=3, sticky="nsew")
        panel.rowconfigure(8, weight=1)
        self.status = ttk.Label(panel, text="作品特集は上映日時を載せずに生成します。", wraplength=600)
        self.status.grid(row=9, column=0, columnspan=3, sticky="w", pady=12)
        actions = ttk.Frame(panel)
        actions.grid(row=10, column=0, columnspan=3, sticky="ew")
        self.start = ttk.Button(actions, text="生成する", command=self.generate)
        self.start.pack(side="left")
        self.open = ttk.Button(actions, text="出力フォルダーを開く", command=self.open_output, state="disabled")
        self.open.pack(side="left", padx=10)
        window.protocol("WM_DELETE_WINDOW", self.close)

    @staticmethod
    def choose_file(variable, patterns):
        selected = filedialog.askopenfilename(filetypes=[("対応ファイル", patterns), ("すべて", "*")])
        if selected:
            variable.set(selected)

    def generate(self):
        title = self.title.get().strip()
        feature = self.mode.get() == "作品特集"
        artwork = self.artwork.get().strip()
        silent = self.silent.get()
        audio = "" if silent else self.audio.get().strip()
        ai = self.ai.get()
        generate_art = self.generate_art.get()
        if feature and not title:
            messagebox.showwarning("作品名が必要です", "作品特集の作品名を入力してください。")
            return
        if artwork and generate_art:
            messagebox.showwarning("画像の設定", "背景画像ファイルかCloudflareでの生成のどちらかを選んでください。")
            return
        if any(value and not Path(value).is_file() for value in (artwork, audio)):
            messagebox.showwarning("ファイルが見つかりません", "背景画像とBGMのパスを確認してください。")
            return
        out = ROOT / "drafts" / f"{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:6]}"
        command = build_command(title, feature, self.format.get(), artwork, audio, silent, ai,
                                generate_art, self.facts.get("1.0", "end").strip(), out)
        try:
            out.mkdir(parents=True)
            self.log = (out / "generation.log").open("w", encoding="utf-8")
            self.process = subprocess.Popen(command, cwd=ROOT, stdout=self.log, stderr=subprocess.STDOUT,
                                            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as error:
            if self.log:
                self.log.close()
                self.log = None
            messagebox.showerror("起動できません", str(error))
            return
        self.output = out
        self.status.configure(text="生成中です。画像生成を使う場合は時間がかかることがあります。")
        self.start.configure(state="disabled")
        self.open.configure(state="disabled")
        self.window.after(250, self.check_progress)

    def check_progress(self):
        result = self.process.poll()
        if result is None:
            self.window.after(250, self.check_progress)
            return
        self.process = None
        self.log.close()
        self.log = None
        self.start.configure(state="normal")
        self.open.configure(state="normal")
        if result == 0:
            self.status.configure(text=f"生成しました。保存先：{self.output.name}")
        else:
            log_lines = (self.output / "generation.log").read_text(encoding="utf-8", errors="replace").splitlines()
            self.status.configure(text=log_lines[-1] if log_lines else f"生成に失敗しました（終了コード {result}）。")

    def open_output(self):
        if self.output:
            os.startfile(self.output)

    def close(self):
        if self.process:
            messagebox.showinfo("生成中", "生成が終わってから画面を閉じてください。")
        else:
            self.window.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    window = tk.Tk()
    DraftWindow(window)
    window.mainloop()


if __name__ == "__main__":
    main()
