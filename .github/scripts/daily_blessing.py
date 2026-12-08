#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FORÊ · Daily Blessing Engine
「24 Days of Fortune」事件引擎：每天产出一张福文卡 + 一套 Pinterest/X 文案。

用法:
  python3 daily_blessing.py --day 1 --outdir out/
  python3 daily_blessing.py --date 2026-12-08 --outdir out/

产出:
  out/NNN_CODE.jpg          1000x1500 竖版图
  out/NNN_CODE.json         完整内容包（图/标题/描述/标签/X 文案/落地链接）
  out/copy-YYYY-MM-DD.md    可直接复制粘贴的发帖清单
"""
import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pin_maker import make_pin, parse_seal  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))

# 事件：2026-12-08 → 2027-01-01，共 25 天；取 24 天倒计时
EVENT_START = dt.date(2026, 12, 8)
EVENT_DAYS = 24

LANDING = "https://forerui.com/collections/blind-box"
SLOGAN_EN = "Where Science Ends, Mystery Begins."
SLOGAN_ZH = "科学的尽头是玄学"

# 按 Pinterest 真实搜索需求排序的选字序列（避开「雷法镇邪」这类无搜索量的）
SEQUENCE = [
    "Y01",   # 福星高照  good luck
    "FY01",  # 招财进宝  wealth
    "Y17",   # 寿比南山  longevity
    "R05",   # 永结同心  love
    "FY08",  # 日进斗金  money
    "Y02",   # 瑞气盈门  auspicious
    "Y06",   # 福寿双全  blessing+longevity
    "R03",   # 花好月圆  love/marriage
    "FY03",  # 金玉满堂  wealth
    "Y12",   # 万事亨通  everything goes well
    "R01",   # 琴瑟和鸣  harmony
    "FY11",  # 步步高升  promotion
    "Y16",   # 福如东海  blessing
    "R10",   # 地久天长  everlasting
    "FY07",  # 鸿运当头  good fortune
    "Y08",   # 百福具臻  many blessings
    "R22",   # 团圆美满  reunion
    "FY06",  # 财运亨通  wealth flow
    "Y20",   # 安居乐业  peaceful home
    "R06",   # 连理同枝  love
    "FY12",  # 心想事成  wishes come true
    "Y24",   # 前程似锦  bright future
    "R25",   # 幸福永驻  happiness
    "Y09",   # 千祥云集  auspicious signs
]

# 搜索词映射：code 前缀/具体字 → Pinterest 上真有人搜的英文关键词
KEYWORDS = {
    "Y01": ("chinese symbol for good luck", "good luck charm", "chinese blessing"),
    "Y02": ("chinese good luck decor", "auspicious symbol", "feng shui"),
    "Y06": ("chinese symbol for longevity", "blessing and longevity", "good fortune"),
    "Y08": ("chinese blessing symbol", "many blessings", "good luck gift"),
    "Y09": ("auspicious symbols", "chinese good fortune", "lucky charm"),
    "Y12": ("chinese symbol for success", "everything goes well", "good luck"),
    "Y16": ("chinese blessing", "good fortune symbol", "luck charm"),
    "Y17": ("chinese symbol for longevity", "long life symbol", "health and long life"),
    "Y20": ("peaceful home symbol", "chinese home blessing", "feng shui home"),
    "Y24": ("chinese symbol for future", "success symbol", "good luck career"),
    "FY01": ("chinese wealth symbol", "money luck charm", "prosperity symbol"),
    "FY03": ("wealth and prosperity", "chinese gold symbol", "money charm"),
    "FY06": ("wealth luck", "money flowing", "prosperity charm"),
    "FY07": ("good fortune coming", "lucky symbol", "fortune charm"),
    "FY08": ("chinese money symbol", "wealth charm", "abundance"),
    "FY11": ("chinese symbol for promotion", "career success", "step by step success"),
    "FY12": ("chinese wish come true", "manifestation symbol", "good luck"),
    "R01": ("chinese symbol for love", "marriage harmony", "couples gift"),
    "R03": ("chinese wedding symbol", "love and marriage", "romantic gift"),
    "R05": ("chinese symbol for love", "eternal love", "couples gift"),
    "R06": ("love symbol", "two hearts", "anniversary gift"),
    "R10": ("everlasting love", "love symbol", "couples gift"),
    "R22": ("family reunion", "chinese family blessing", "togetherness"),
    "R25": ("happiness symbol", "joy and happiness", "chinese blessing"),
}

HASHTAGS = [
    "#chinesesymbol", "#goodluckcharm", "#fengshui", "#chineseblessing",
    "#orientalart", "#luckycharm", "#prosperity", "#mindfulness",
    "#wallartprint", "#chinesecalligraphy", "#manifestation", "#giftideas",
]

# 24 条手写英文短文案（替代机器生成的原故事，保证可读、含搜索意图）
STORIES = {
    "Y01": "福星 is the star of good fortune in the old Chinese almanac. When it was said to be over your house, you did not have to explain your luck to anyone.",
    "FY01": "招财 brings wealth in, 进宝 brings treasure home. Shopkeepers have painted these four characters on their doors for six hundred years — facing the street, not the room.",
    "Y17": "南山 is the southern mountain, the one that does not move. It is carved into walking sticks and painted on birthday scrolls for the old, because stillness is the wish.",
    "R05": "同心 is one heart, shared. It is the phrase embroidered on wedding pillows, and nobody has improved on it in a thousand years.",
    "FY08": "A 斗 is the old grain measure. The wish is not get rich — it is measure it daily. Wealth as a rhythm, not a lucky strike.",
    "Y02": "瑞气 is the vapor of a good omen. You hang it at the door because the door is where the day first comes in.",
    "Y06": "福 is blessing, 寿 is long life, 双全 is both at once. It is the most common birthday gift in Chinese homes, and the one said with the most feeling.",
    "R03": "The blooming flower and the full moon are the two old emblems of a couple. It is read at weddings, and it means the simplest thing: nothing missing.",
    "FY03": "金 is gold, 玉 is jade — jade for health, gold for luck. A hall full of both is the old picture of enough.",
    "Y12": "亨通 means unobstructed. Not that everything succeeds, but that nothing sticks.",
    "R01": "琴 and 瑟 were two instruments played together in ancient households. Harmony here is not agreement — it is two different sounds that fit.",
    "FY11": "步步 is step by step, 高升 is rising higher. It is said at the start of a job, not the end of one.",
    "Y16": "东海 is the eastern sea, the one the sun rises out of. The blessing is about size, not luck.",
    "R10": "地久 is earth enduring, 天长 is sky lasting. Said to couples, it is a promise about time, not about feeling.",
    "FY07": "鸿运 is the swan's flight — the big, unmissable luck. 当头 is overhead, arriving. You say it when someone is about to begin something.",
    "Y08": "百福 is a hundred blessings, 具臻 is all of them arriving at once. The old lists were written in hundreds, because one was never enough.",
    "R22": "团圆 is reunion, 美满 is complete and beautiful. It is spoken at the family table, most of all when everyone comes home on the same night.",
    "FY06": "财 is wealth, 运 is its movement. The character is about flow — which is why old merchants said it at the shop door every morning.",
    "Y20": "安居 is a settled home, 乐业 is work you take delight in. It is the oldest description of a good life in Chinese, older than any money blessing.",
    "R06": "连理 is two trees growing into one trunk. It appears in the old poetry for marriage, and it is a picture rather than a vow.",
    "FY12": "心想 is what the heart thinks, 事成 is the thing being done. It is said for wishes that are still quiet — not the ones already spoken out loud.",
    "Y24": "前程 is the road ahead, 似锦 is like brocade. Brocade is woven, not found. The wish is that what comes next gets made well.",
    "R25": "幸福 is happiness, 永驻 is to reside forever. This one is written on the wall rather than the card — it is meant to be seen every day.",
    "Y09": "千祥 is a thousand omens, 云集 is gathering like clouds. Good things arriving in numbers, the way clouds do.",
}


def best_story(code: str, info: dict) -> str:
    return STORIES.get(code) or info["lead"]


def trim_sentences(text: str, limit: int) -> str:
    """按完整句子截断，不切断半句。"""
    import re
    if len(text) <= limit:
        return text
    sents = re.split(r"(?<=[.!?])\s+", text)
    acc = ""
    for s in sents:
        trial = (acc + " " + s).strip()
        if len(trial) > limit:
            break
        acc = trial
    return acc or sents[0]


def pick_code(day: int) -> str:
    return SEQUENCE[(day - 1) % len(SEQUENCE)]


def build_copy(code: str, day: int, info: dict) -> dict:
    kws = KEYWORDS.get(code, ("chinese blessing symbol", "good luck charm", "feng shui"))
    primary = kws[0]
    title = f"{primary.title()} · {info['zh']} — {info['en']} | FORÊ"
    if len(title) > 100:
        title = title[:97] + "…"

    story = best_story(code, info)

    desc = (
        f"{info['zh']} ({info['en']}). {story}\n\n"
        f"A hand-inked Chinese blessing seal — {primary}. "
        f"Day {day:02d} of 24 in our FORÊ Fortune Countdown.\n\n"
        f"Get yours → {LANDING}\n"
        f"{SLOGAN_EN} {SLOGAN_ZH}"
    )

    # X: 280 权重（中文按 2 计），正文按整句截
    def weight(s):
        return sum(2 if "\u4e00" <= c <= "\u9fff" else 1 for c in s)

    tail = f"\n\n{LANDING}\n\n{SLOGAN_EN}\n{SLOGAN_ZH}"
    head = f"Day {day:02d}/24 · {info['zh']} — {info['en']}.\n\n"
    budget = 280 - weight(head) - weight(tail)
    body = trim_sentences(story, budget)
    x_text = head + body + tail

    return {
        "day": day,
        "code": code,
        "zh": info["zh"],
        "en": info["en"],
        "image": f"{day:03d}_{code}.jpg",
        "pinterest": {
            "title": title,
            "description": desc,
            "alt_text": f"{info['zh']} {info['en']} — Chinese blessing seal, {primary}",
            "board": "FORÊ · Chinese Blessing Cards",
            "link": LANDING,
            "hashtags": HASHTAGS,
        },
        "x": x_text,
        "keywords": list(kws),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", type=int)
    ap.add_argument("--days", help="多天，如 1,2,3")
    ap.add_argument("--date")
    ap.add_argument("--outdir", default="out")
    a = ap.parse_args()

    if a.days:
        for d in [int(x) for x in a.days.split(",") if x.strip()]:
            run_day(max(1, min(EVENT_DAYS, d)), a.outdir)
        return

    if a.day:
        day = a.day
    elif a.date:
        d = dt.date.fromisoformat(a.date)
        day = (d - EVENT_START).days + 1
    else:
        today = dt.date.today()
        day = (today - EVENT_START).days + 1

    run_day(max(1, min(EVENT_DAYS, day)), a.outdir)


def write_pin_page(copy: dict, outdir: str, pages_base: str) -> str:
    """生成一个带 og:image 的极简页，供 Pinterest「从网址收藏」抓图。"""
    day = copy["day"]
    rel_dir = outdir.replace("\\", "/").lstrip("./")
    img_url = f"{pages_base.rstrip('/')}/{rel_dir}/{copy['image']}"
    page_url = f"{pages_base.rstrip('/')}/{rel_dir}/pin-{day:02d}.html"
    desc = copy["pinterest"]["description"].split("\n\n")[0]

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{copy['pinterest']['title']}</title>
<meta name="description" content="{desc}">
<meta property="og:type" content="article">
<meta property="og:title" content="{copy['pinterest']['title']}">
<meta property="og:description" content="{desc}">
<meta property="og:image" content="{img_url}">
<meta property="og:image:width" content="1000">
<meta property="og:image:height" content="1500">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{img_url}">
<link rel="canonical" href="{page_url}">
<style>
:root{{--paper:#EDE4D3;--ink:#2B2118;--verm:#C02000;--gold:#B08A3E;--muted:#7A6A56}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:var(--paper);color:var(--ink);font-family:Georgia,"Songti SC",serif;text-align:center;padding:28px 18px 60px}}
img{{max-width:100%;width:760px;height:auto;border:1px solid rgba(176,138,62,.35);display:block;margin:0 auto}}
h1{{font-size:22px;font-weight:400;margin:26px auto 8px;max-width:720px;line-height:1.5}}
p{{color:var(--muted);font-size:14px;line-height:1.8;max-width:640px;margin:12px auto}}
a.cta{{display:inline-block;margin-top:22px;padding:14px 34px;background:var(--verm);color:#F5EFE2;text-decoration:none;letter-spacing:2px;font-size:14px}}
.small{{font-size:11px;color:#9A8B76;margin-top:26px}}
</style>
</head>
<body>
<img src="{copy['image']}" alt="{copy['pinterest']['alt_text']}" width="1000" height="1500">
<h1>{copy['zh']} — {copy['en']}</h1>
<p>{desc}</p>
<a class="cta" href="{LANDING}">Make this seal yours · 请这一枚福文 →</a>
<p class="small">{SLOGAN_EN} · {SLOGAN_ZH}</p>
</body>
</html>
"""
    path = os.path.join(outdir, f"pin-{day:02d}.html")
    open(path, "w", encoding="utf-8").write(html)
    return page_url


def run_day(day: int, outdir: str, pages_base: str = "https://tatasun-vip.github.io/forerui-pages"):
    code = pick_code(day)
    info = parse_seal(code)
    story = best_story(code, info)

    os.makedirs(outdir, exist_ok=True)
    img_path = os.path.join(outdir, f"{day:03d}_{code}.jpg")
    make_pin(code, day, EVENT_DAYS, img_path, story=story)

    copy = build_copy(code, day, info)
    json_path = os.path.join(outdir, f"{day:03d}_{code}.json")
    json.dump(copy, open(json_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    md_path = os.path.join(outdir, f"copy-day{day:02d}.md")
    page_url = write_pin_page(copy, outdir, pages_base)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(f"# Day {day:02d} / {EVENT_DAYS} — {info['zh']} {info['en']}\n\n")
        f.write(f"**图片**：`{os.path.basename(img_path)}`\n\n")
        f.write(f"**一键 pin 页**（Pinterest「从网址收藏」粘这个）：{page_url}\n\n")
        f.write("## Pinterest\n\n")
        f.write(f"**Board**: {copy['pinterest']['board']}\n\n")
        f.write(f"**Title**\n\n```\n{copy['pinterest']['title']}\n```\n\n")
        f.write(f"**Description**\n\n```\n{copy['pinterest']['description']}\n```\n\n")
        f.write(f"**Link**: {LANDING}\n\n")
        f.write(f"**Alt text**: {copy['pinterest']['alt_text']}\n\n")
        f.write("## X\n\n```\n" + copy["x"] + "\n```\n\n")
        f.write("## Hashtags\n\n" + " ".join(HASHTAGS) + "\n")

    print(f"Day {day:02d} · {code} · {info['zh']} · {info['en']}")
    print(f"  image : {img_path}")
    print(f"  json  : {json_path}")
    print(f"  copy  : {md_path}")
    print(f"  page  : {page_url}")
    print(f"  title : {copy['pinterest']['title']}")


if __name__ == "__main__":
    main()
