#!/usr/bin/env python3
"""
Deterministic X post generator for FORÊ (backup when LLM unavailable).
Reuses the template_post logic from x_post.py inline.
"""
import json
import os
import random
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

BLESSINGS_URL = (
    "https://raw.githubusercontent.com/tatasun-vip/"
    "chinese-blessing-seals/main/data/blessings.json"
)

HISTORY_FILE = "x-posts.jsonl"
MAX_LEN = 280

DISCOVER_TAGS = [
    "Mindfulness", "Meditation", "SlowLiving", "Buddhism", "Calm",
    "Journaling", "Ritual", "ChineseCulture", "InnerPeace", "Stillness",
    "Gratitude", "MindfulLiving",
]

BANNED = [
    "治愈", "疗愈", "治疗", "保证", "有效率", "包治", "算命", "风水改运",
    "cure", "heal", "guarantee", "therapeutic",
]

PILLARS = [
    {"key": "card-drop", "label": "每日福文"},
    {"key": "quiet-philosophy", "label": "佛系箴言"},
    {"key": "behind-the-scenes", "label": "手绘幕后"},
    {"key": "use-case", "label": "生活场景"},
    {"key": "membership", "label": "会员叙事"},
    {"key": "story-serial", "label": "连载故事"},
]


def log(msg: str) -> None:
    print(f"[gen] {msg}", file=sys.stderr)


def fetch_json(url: str, timeout: int = 30):
    req = urllib.request.Request(url, headers={"User-Agent": "Fore-Agent/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def load_cards() -> list:
    try:
        data = fetch_json(BLESSINGS_URL)
        if isinstance(data, dict):
            data = data.get("blessings") or data.get("cards") or list(data.values())
        return data
    except Exception as e:
        log(f"拉取 124 卡失败：{e}")
        return []


def load_history() -> list:
    if not os.path.exists(HISTORY_FILE):
        return []
    out = []
    try:
        with open(HISTORY_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
    except Exception as e:
        log(f"读历史失败：{e}")
    return out


def similar(a: str, b: str) -> float:
    sa, sb = set(a.lower()), set(b.lower())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def clip_en(text: str, limit: int = MAX_LEN) -> str:
    if len(text) <= limit:
        return text
    link = ""
    m = re.search(r"https?://\S+", text)
    if m:
        link = m.group(0)
    head = text[: m.start()].rstrip() if m else text
    room = limit - len(link) - 1
    if room < 40:
        return (link + " " + head[: max(0, limit - len(link) - 1)]).strip()[:limit]
    if len(head) > room:
        cut = head[:room]
        sp = cut.rfind(" ")
        if sp > room * 0.55:
            cut = cut[:sp]
        head = cut.rstrip().rstrip(",.;:!?—-")
    sep = "" if head.endswith((" ", "…")) else "…"
    result = (head + sep + " " + link).strip()
    return result[:limit] if len(result) > limit else result


def clip_zh(text: str, limit: int = 140) -> str:
    if len(text) <= limit:
        return text
    m = re.search(r"https?://\S+", text)
    link = m.group(0) if m else ""
    head = text[: m.start()].rstrip() if m else text
    room = limit - len(link) - 1
    if room < 30:
        return (link + "…")[:limit]
    return (head[:room].rstrip() + "…\n" + link)[: limit + len(link) + 2]


def has_banned(text: str) -> list:
    low = text.lower()
    return [w for w in BANNED if w.lower() in low]


def template_post(cards: list, pillar: dict, rng: random.Random) -> dict:
    card = rng.choice(cards) if cards else {
        "chinese": "福星高照",
        "english": "Blessings of the Auspicious Star",
        "story": {"zh": "有些好运不用等，它只是需要你带着它走一段路。"},
    }
    link = "https://forerui.com/collections/blind-box"
    zh = f"{card['chinese']} —— {card.get('story', {}).get('zh', '')[:40]}…\n{link}"
    en = f"{card['english']}.\n\n{card.get('story', {}).get('en', '')[:150]}\n\n{link}"
    return {
        "zh": zh,
        "en": clip_en(en),
        "tags": ["Mindfulness", "Meditation", "SlowLiving"],
        "reply_hooks": ["你今天最想被哪四个字护着？", "这副手印，你会做到第几个？"],
        "pillar": pillar["key"],
        "card": card.get("chinese", ""),
    }


def generate_seeded(seed: int) -> dict:
    rng = random.Random(seed)
    cards = load_cards()
    history = load_history()
    log(f"卡片 {len(cards)} 枚，历史帖子 {len(history)} 条")

    pillar = PILLARS[seed % len(PILLARS)]
    card = rng.choice(cards) if cards else None

    post = template_post(cards, pillar, rng)

    banned = has_banned(post.get("en", "") + post.get("zh", ""))
    if banned:
        log(f"命中禁用词 {banned}，回退模板")
        post = template_post(cards, pillar, rng)

    dup = False
    for h in history[-20:]:
        if similar(post.get("en", ""), h.get("en", "")) > 0.72:
            dup = True
            break
    if dup and history:
        log("与历史重复，换支柱重试")
        pillar = PILLARS[(seed + 1) % len(PILLARS)]
        post = template_post(cards, pillar, rng)

    post["pillar"] = pillar["key"]
    post["card"] = card.get("chinese", "") if card else ""
    post["en"] = clip_en(post["en"])
    post["zh"] = clip_zh(post.get("zh", ""))

    tags = [t.strip().lstrip("#") for t in (post.get("tags") or [])]
    good = [t for t in tags if t in DISCOVER_TAGS]
    if len(good) < 3:
        good += [t for t in DISCOVER_TAGS if t not in good][: 3 - len(good)]
    post["tags"] = good[:3]

    code = (card or {}).get("code", "")
    if code:
        post["image_url"] = (
            f"https://forerui.com/images/runes/ed01/{code.upper()}_front.png"
        )

    post["length_en"] = len(post.get("en", ""))
    post["date"] = __import__("time").strftime("%Y-%m-%d")
    return post


if __name__ == "__main__":
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else int(__import__("time").time() // 3600)
    out_path = sys.argv[2] if len(sys.argv) > 2 else None

    post = generate_seeded(seed)
    out = json.dumps(post, ensure_ascii=False, indent=2)

    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(out)
        log(f"已写入 {out_path}")
    else:
        print(out)
