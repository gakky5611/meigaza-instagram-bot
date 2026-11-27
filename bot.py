from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
import argparse
import json
import re
import subprocess

from bs4 import BeautifulSoup, Tag
from PIL import Image, ImageDraw, ImageFont
from imageio_ffmpeg import get_ffmpeg_exe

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


def pick(rows, now):
    films = defaultdict(set)
    for theater, title, day, hour, details, source in rows:
        screening = datetime.combine(day, time.fromisoformat(hour), JST)
        if now + timedelta(hours=12) <= screening <= now + timedelta(days=8):
            films[theater, title, details, source].add(screening)
    if not films:
        raise ValueError("今後8日間に確認できる上映がありません")
    return min(films.items(), key=lambda entry: (min(entry[1]), entry[0]))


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


def card(path, height, label, title, subtitle, footer, accent):
    if FONT is None:
        raise RuntimeError("日本語フォント Noto Sans CJK または BIZ UDゴシックが必要です")
    img = Image.new("RGB", (1080, height), "#161820")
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
    args = parser.parse_args()
    now = datetime.now(JST)
    rows = []
    for name, url, extract in (("早稲田松竹", WASEDA, waseda), ("新文芸坐", SHIN, shin)):
        if args.theater and name != args.theater:
            continue
        rows.extend(extract(fetch(url), now.date()))
    (theater, title, details, source), screenings = pick(rows, now)
    nearest = min(screenings)
    slot = f"{nearest.month}/{nearest.day}  {nearest:%H:%M}"
    notes = json.loads(args.notes.read_text(encoding="utf-8-sig")) if args.notes else {}
    note = notes.get(title, {})
    intro = note.get("intro") or f"{theater}でスクリーン上映。"
    review = note.get("review")
    caption = [
        f"今週の名画座｜『{title}』", intro, details,
        f"上映例　{slot}（日本時間）\n劇場　{theater}",
        f"上映の詳細は劇場公式サイトへ\n{source}", "#東京映画 #名画座",
    ]
    if note.get("source") and note["source"] != source:
        caption.insert(-1, f'作品紹介の出典\n{note["source"]}')
    if review:
        caption.insert(3, f"鑑賞メモ\n{review}")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "caption.txt").write_text("\n\n".join(filter(None, caption)) + "\n", encoding="utf-8")
    meta = {"title": title, "theater": theater, "source": source,
            "generated_at": now.isoformat(), "screenings": [dt.isoformat() for dt in sorted(screenings)]}
    (args.out / "screening.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    card(args.out / "card.jpg", 1350, "今週の一本", title, f"{theater}\n{slot}", "上映の詳細は劇場公式サイトへ", "#e8ad65")
    frames = (
        ("今週の一本", title, theater, "#e8ad65"),
        ("作品紹介", note.get("reel") or note.get("intro") or details or title, "", "#8ac7c2"),
        ("上映案内", theater, slot, "#e8ad65"),
    )
    for index, (label, headline, subtitle, accent) in enumerate(frames):
        card(args.out / f"frame-{index}.jpg", 1920, label, headline, subtitle, "上映の詳細は劇場公式サイトへ", accent)
    command = [get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y"]
    for index in range(len(frames)):
        command += ["-loop", "1", "-framerate", "24", "-t", "5", "-i", str(args.out / f"frame-{index}.jpg")]
    command += [
        "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]", "-map", "[v]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-threads", "4", "-movflags", "+faststart",
        str(args.out / "reel.mp4"),
    ]
    subprocess.run(command, check=True)
    print(f"{theater}: {title} / {slot}")


if __name__ == "__main__":
    main()


