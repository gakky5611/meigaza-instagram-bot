from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
import argparse
import json
import re
import subprocess

from bs4 import BeautifulSoup, Tag
from PIL import Image, ImageDraw, ImageFont, ImageOps
from imageio_ffmpeg import get_ffmpeg_exe

import editorial_ai

JST = timezone(timedelta(hours=9))
WASEDA = "https://wasedashochiku.co.jp/"
SHIN = "https://www.shin-bungeiza.com/schedule"
CLOCK = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
FONT = next((p for p in (
    Path("C:/Windows/Fonts/BIZ-UDGothicB.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
) if p.exists()), None)


def fetch(url):
    request = Request(url, headers={"User-Agent": "MeigazaGuide/1.0"})
    with urlopen(request, timeout=20) as response:
        return BeautifulSoup(response.read(), "html.parser", from_encoding="utf-8")


def nearby_date(month, day, anchor):
    candidates = []
    for year in (anchor.year - 1, anchor.year, anchor.year + 1):
        try:
            candidates.append(date(year, month, day))
        except ValueError:
            continue
    return min(candidates, key=lambda value: abs(value - anchor))


def waseda(soup, today):
    tables = soup.select("table.top-schedule-area")
    if not tables:
        raise ValueError("早稲田松竹の上映表が見つかりません")
    films = {box.h3.get_text(strip=True): box for box in soup.select(".top-sakuhin-box") if box.h3}
    for table in tables:
        header = table.select_one("thead")
        if not header:
            continue
        dates = re.findall(r"(\d{1,2})/(\d{1,2})", header.get_text())
        if not 1 <= len(dates) <= 2:
            continue
        start = nearby_date(*map(int, dates[0]), today)
        end = nearby_date(*map(int, dates[-1]), start)
        if not 0 <= (end - start).days <= 14:
            continue
        for row in table.select("tr.schedule-item"):
            if not row.th:
                continue
            title = row.th.get_text(" ", strip=True)
            times = sorted({str(cell.contents[0]).strip() for cell in row.select("td")
                            if cell.contents and CLOCK.fullmatch(str(cell.contents[0]).strip())})
            box = films.get(title)
            details = box.p.get_text(" ", strip=True) if box and box.p else ""
            link = box.select_one("a[href]") if box else None
            source = link["href"] if link else WASEDA
            for offset in range((end - start).days + 1):
                for hour in times:
                    yield "早稲田松竹", title, start + timedelta(days=offset), hour, details, source


def shin(soup, today):
    blocks = soup.select(".schedule-content-txt")
    if not blocks:
        raise ValueError("新文芸坐の上映表が見つかりません")
    for block in blocks:
        for info in block.select(".nihon-date small"):
            sibling = info.previous_sibling
            if isinstance(sibling, Tag) and sibling.name == "a":
                sibling = sibling.get_text(" ", strip=True)
            if isinstance(sibling, str):
                info["data-title"] = sibling.strip()
        details = {info["data-title"]: info.get_text(" ", strip=True)
                   for info in block.select("small[data-title]")}
        day = None
        for item in block.select("h2, .schedule-program"):
            if item.name == "h2":
                match = re.match(r"(?:(\d{1,2})/)?(\d{1,2})\s*[（(]", item.get_text(strip=True))
                if not match:
                    day = None
                    continue
                month, number = match.groups()
                if month:
                    day = nearby_date(int(month), int(number), today)
                elif day:
                    next_day = day + timedelta(days=1)
                    while next_day.day != int(number) and (next_day - day).days < 31:
                        next_day += timedelta(days=1)
                    day = next_day if next_day.day == int(number) else None
            elif day and item.p:
                title = item.p.get_text(" ", strip=True)
                for slot in item.select("li"):
                    hour = slot.get_text(strip=True)
                    if CLOCK.fullmatch(hour):
                        yield "新文芸坐", title, day, hour, details.get(title, ""), SHIN


def pick(rows, now, known_titles=()):
    films = defaultdict(set)
    for theater, title, day, hour, details, source in rows:
        screening = datetime.combine(day, time.fromisoformat(hour), JST)
        if now + timedelta(hours=12) <= screening <= now + timedelta(days=8):
            films[theater, title, details, source].add(screening)
    if not films:
        raise ValueError("今後8日間に確認できる上映がありません")
    return min(films.items(), key=lambda entry: (entry[0][1] in known_titles, min(entry[1]), entry[0]))


def read_candidate(path):
    if path.is_dir():
        candidate = path / "candidate.json"
        path = candidate if candidate.is_file() else path / "screening.json"
    record = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(record.get("title"), str) or not record["title"].strip():
        raise ValueError("引き継ぎファイルに作品名がありません")
    # Earlier releases put verified film metadata in the generated caption only.
    if "details" not in record:
        caption = path.with_name("caption.txt")
        if caption.is_file():
            paragraphs = caption.read_text(encoding="utf-8-sig").split("\n\n")
            record["details"] = next((part.strip() for part in paragraphs
                                      if re.match(r"^[（(]\d{4}.*分", part.strip())
                                      or re.match(r"^.{1,80}監督作品／\d{4}年", part.strip())), "")
    return record


def lines(draw, string, font, limit):
    line = ""
    result = []
    for character in string:
        if character == "\n" or (line and draw.textlength(line + character, font=font) > limit):
            result.append(line)
            line = ""
        if character != "\n":
            line += character
    return result + [line]


def card(path, height, label, title, subtitle, footer, accent, artwork=None):
    if FONT is None:
        raise RuntimeError("日本語フォント Noto Sans CJK または BIZ UDゴシックが必要です")
    img = Image.new("RGB", (1080, height), "#161820")
    if artwork:
        with Image.open(artwork) as original:
            img = ImageOps.fit(ImageOps.exif_transpose(original).convert("RGB"), img.size)
        shade = Image.new("L", (1, height))
        shade.putdata([max(38, 185 - abs(y - int(height * 0.29)) // 4, 190 - (height - y) // 3)
                       for y in range(height)])
        img = Image.composite(Image.new("RGB", img.size, "#080e18"), img, shade.resize(img.size))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((65, 65, 1015, height - 65), radius=26, outline="#55545b", width=2)
    for y in range(112, height - 100, 58):
        for x in (42, 1025):
            draw.rounded_rectangle((x, y, x + 12, y + 20), radius=3, fill="#55545b")
    draw.text((125, 143), "東京の名画座", font=ImageFont.truetype(str(FONT), 34), fill="#f6f0df")
    draw.line((125, 225, 955, 225), fill=accent, width=5)
    draw.text((125, 292), label, font=ImageFont.truetype(str(FONT), 45), fill=accent)
    size = 80
    while True:
        font = ImageFont.truetype(str(FONT), size)
        wrapped = lines(draw, title, font, 830)
        if len(wrapped) * int(size * 1.28) <= height - 740 or size <= 33:
            break
        size -= 4
    y = 410
    for line in wrapped:
        draw.text((125, y), line, font=font, fill="#f6f0df")
        y += int(size * 1.28)
    font = ImageFont.truetype(str(FONT), 38)
    for line in lines(draw, subtitle, font, 830)[:4]:
        draw.text((125, y + 62), line, font=font, fill="#e0d8c8")
        y += 55
    draw.line((125, height - 214, 955, height - 214), fill="#55545b", width=2)
    draw.text((125, height - 175), footer, font=ImageFont.truetype(str(FONT), 33), fill=accent)
    img.save(path, quality=93)


def main():
    parser = argparse.ArgumentParser(description="名画座のInstagram投稿素材を生成")
    parser.add_argument("--out", type=Path, default=Path("drafts"))
    parser.add_argument("--notes", type=Path, help="作品名をキーにした紹介・鑑賞メモのJSON")
    parser.add_argument("--theater", choices=("早稲田松竹", "新文芸坐"))
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--title", help="作品名を完全一致で指定")
    selection.add_argument("--from-draft", type=Path, help="候補JSON、または既存の下書きフォルダー")
    parser.add_argument("--discover-only", action="store_true", help="候補JSONを保存し、生成APIを呼ばずに終了")
    parser.add_argument("--feature", action="store_true", help="上映日時を掲載しない作品特集")
    parser.add_argument("--format", choices=("all", "caption", "card", "reel"), default="all")
    images = parser.add_mutually_exclusive_group()
    images.add_argument("--artwork", type=Path, help="背景画像（JPGまたはPNG）")
    images.add_argument("--generate-art", action="store_true", help="Cloudflare Workers AIで背景を生成")
    parser.add_argument("--ai", action="store_true", help="Geminiで考察とイメージ案を下書き")
    parser.add_argument("--facts", help="作品の公式あらすじや確認済みの事実（--ai用）")
    music = parser.add_mutually_exclusive_group()
    music.add_argument("--audio", type=Path, help="動画に入れる利用可能な音源")
    music.add_argument("--silent", action="store_true", help="Instagramの楽曲追加用に無音で出力")
    args = parser.parse_args()
    now = datetime.now(JST)
    notes = json.loads(args.notes.read_text(encoding="utf-8-sig")) if args.notes else {}
    if args.from_draft:
        record = read_candidate(args.from_draft)
        title = record["title"]
        details = record.get("details", "")
        source = record.get("source", "")
        theater = "" if args.feature else record.get("theater", "")
        now_future = {datetime.fromisoformat(value).astimezone(JST) for value in record.get("screenings", [])}
        screenings = set() if args.feature else {slot for slot in now_future if slot > now}
        if now_future and not screenings and not args.feature:
            parser.error("引き継いだ上映日時は終了しています。作品特集にする場合は --feature を追加してください")
    elif args.feature:
        if not args.title or (args.title not in notes and not (args.ai and args.facts)):
            parser.error("--feature には登録済みの作品名、または --title と --ai --facts が必要です")
        theater, title, details, source = "", args.title, "", ""
        screenings = set()
    else:
        rows = []
        for name, url, extract in (("早稲田松竹", WASEDA, waseda), ("新文芸坐", SHIN, shin)):
            if args.theater and name != args.theater:
                continue
            rows.extend(extract(fetch(url), now.date()))
        if args.title:
            rows = [row for row in rows if row[1] == args.title]
        if (args.ai or args.discover_only) and not args.facts:
            rows = [row for row in rows if row[4] or notes.get(row[1], {}).get("intro")]
        known_titles = notes if not args.title else ()
        (theater, title, details, source), screenings = pick(rows, now, known_titles)
    args.out.mkdir(parents=True, exist_ok=True)
    inherited_facts = record.get("facts", "") if args.from_draft else ""
    extra_facts = "\n".join(dict.fromkeys(filter(None, (inherited_facts, args.facts))))
    candidate = {"title": title, "theater": theater, "details": details, "facts": extra_facts,
                 "source": source, "generated_at": now.isoformat(),
                 "screenings": [dt.isoformat() for dt in sorted(screenings)]}
    (args.out / "candidate.json").write_text(json.dumps(candidate, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.discover_only:
        print(f"{title} / {args.out / 'candidate.json'}")
        return
    note = notes.get(title, {})
    if args.ai:
        facts = "\n".join(filter(None, (details, note.get("intro"), extra_facts)))
        if not facts:
            parser.error("--ai を使うには --facts で作品の確認資料を指定してください")
        note = {**note, **editorial_ai.draft(title, facts)}
    nearest = min(screenings, default=None)
    slot = f"{nearest.month}/{nearest.day}  {nearest:%H:%M}" if nearest else ""
    intro = note.get("intro") or f"{theater}でスクリーン上映。"
    review = note.get("review")
    analysis = note.get("analysis")
    artwork = args.artwork or (args.notes.parent / note["artwork"] if note.get("artwork") else None)
    if args.generate_art and args.format != "caption":
        if not note.get("image_prompt"):
            parser.error("--generate-art には notes の image_prompt または --ai が必要です")
        artwork = editorial_ai.generate_art(note["image_prompt"], args.out / "theme-art.jpg")
    audio = None if args.silent else (args.audio or (args.notes.parent / note["audio"] if note.get("audio") else None))
    footer = "上映の詳細は劇場公式サイトへ" if screenings else note.get("credit", "作品特集")
    caption = [
        f"東京の名画座｜『{title}』", intro,
        f"見どころ・考察\n{analysis}" if analysis else "", details,
        f"上映例　{slot}（日本時間）\n劇場　{theater}" if screenings else "",
        f"上映の詳細は劇場公式サイトへ\n{source}" if screenings else "",
        "画像は作品テーマをもとにしたイメージです。" if artwork else "",
        "#東京映画 #名画座",
    ]
    if source and not screenings:
        caption.insert(-1, f"作品情報の出典\n{source}")
    if note.get("source") and note["source"] != source:
        caption.insert(-1, f'作品紹介の出典\n{note["source"]}')
    if args.ai:
        caption.insert(-1, "考察はAI下書きです。公開前にご確認ください。")
    if review:
        caption.insert(3, f"鑑賞メモ\n{review}")
    if note.get("image_prompt"):
        (args.out / "image-prompt.txt").write_text(note["image_prompt"] + "\n", encoding="utf-8")
    if args.format in ("all", "caption"):
        (args.out / "caption.txt").write_text("\n\n".join(filter(None, caption)) + "\n", encoding="utf-8")
    (args.out / "screening.json").write_text(json.dumps(candidate, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.format in ("all", "card"):
        caption_line = f"{theater}\n{slot}" if screenings else note.get("hook", "")
        card(args.out / "card.jpg", 1350, "今週の一本" if screenings else "作品特集",
             title, caption_line, footer, "#e8ad65", artwork)
    if args.format not in ("all", "reel"):
        return

    frames = (
        ("今週の一本" if screenings else "作品特集", title, note.get("hook") or theater, "#e8ad65"),
        ("見どころ" if analysis else "作品紹介",
         note.get("reel") or note.get("intro") or details or title, "", "#8ac7c2"),
        ("上映案内" if screenings else "観るときの視点",
         theater if screenings else note.get("question", title), slot, "#e8ad65"),
    )
    for index, (label, headline, subtitle, accent) in enumerate(frames):
        card(args.out / f"frame-{index}.jpg", 1920, label, headline, subtitle, footer, accent, artwork)
    command = [get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y"]
    for index in range(len(frames)):
        command += ["-loop", "1", "-framerate", "24", "-t", "5", "-i", str(args.out / f"frame-{index}.jpg")]
    if audio:
        command += ["-i", str(audio)]
    command += [
        "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]", "-map", "[v]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-threads", "4", "-movflags", "+faststart",
    ]
    if audio:
        command += ["-map", "3:a:0", "-af", "apad,afade=t=out:st=13:d=2",
                    "-c:a", "aac", "-ar", "48000", "-b:a", "160k"]
    command += ["-t", "15", str(args.out / "reel.mp4")]
    subprocess.run(command, check=True)
    print(f"{theater or '作品特集'}: {title} / {slot}")


if __name__ == "__main__":
    main()
