#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FORÊ · Pinterest Pin Maker
从 seal/{CODE}/index.html 提取四字福文与英文名，生成 1000x1500 竖版 pin 图。

用法:
  python3 pin_maker.py --code B01 --out /tmp/B01_pin.jpg
  python3 pin_maker.py --batch 1,2,3 --outdir /tmp/pins
"""
import argparse
import html
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1000, 1500
PAPER = (237, 228, 211)
PAPER_LIGHT = (245, 239, 226)
INK = (43, 33, 24)
VERM = (192, 32, 0)
GOLD = (176, 138, 62)
MUTED = (122, 106, 86)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))

FONT_CANDIDATES_CN = [
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSerifCJK-Regular.ttc",
]
FONT_CANDIDATES_EN = [
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
]


def _first_existing(paths):
    for p in paths:
        if os.path.exists(p):
            return p
    return None


CN_FONT = _first_existing(FONT_CANDIDATES_CN)
EN_FONT = _first_existing(FONT_CANDIDATES_EN)


def cn(size):
    if not CN_FONT:
        return ImageFont.load_default()
    return ImageFont.truetype(CN_FONT, size, index=0)


def en(size):
    if not EN_FONT:
        return ImageFont.load_default()
    return ImageFont.truetype(EN_FONT, size)


def spaced(draw, xy, text, font, fill, tracking=0, anchor=None):
    """字符间加字距绘制（模拟 letter-spacing）。"""
    if tracking == 0:
        draw.text(xy, text, font=font, fill=fill, anchor=anchor)
        return
    # 先算总宽
    widths = []
    for ch in text:
        bb = draw.textbbox((0, 0), ch, font=font)
        widths.append(bb[2] - bb[0])
    total = sum(widths) + tracking * max(0, len(text) - 1)
    x = xy[0]
    if anchor == "mm":
        x -= total / 2
    elif anchor == "rm":
        x -= total
    for ch, w in zip(text, widths):
        draw.text((x, xy[1]), ch, font=font, fill=fill, anchor="l" + (anchor[1] if anchor else "a"))
        x += w + tracking


def vertical_text(img, draw, chars, font, fill, cx, top, gap):
    """竖排单字，居中于 cx。"""
    y = top
    for ch in chars:
        bb = draw.textbbox((0, 0), ch, font=font)
        w = bb[2] - bb[0]
        h = bb[3] - bb[1]
        draw.text((cx - w / 2 - bb[0], y - bb[1]), ch, font=font, fill=fill)
        y += h + gap
    return y


def paper_texture(size=(W, H), opacity=26):
    """宣纸纤维噪点。"""
    import random
    random.seed(20261208)
    noise = Image.new("L", (size[0] // 3, size[1] // 3))
    px = noise.load()
    for y in range(noise.height):
        for x in range(noise.width):
            px[x, y] = 255 if random.random() > 0.5 else 0
    noise = noise.resize(size, Image.BILINEAR).filter(ImageFilter.GaussianBlur(0.4))
    layer = Image.new("RGB", size, PAPER_LIGHT)
    return Image.composite(layer, Image.new("RGB", size, PAPER), noise.point(lambda v: int(v * opacity / 255)))


def parse_seal(code):
    path = os.path.join(ROOT, "seal", code, "index.html")
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    raw = open(path, encoding="utf-8", errors="replace").read()
    m = re.search(r"<title>(.*?)</title>", raw, re.S)
    title = html.unescape(m.group(1)) if m else ""
    # 玄天镇岳 · Mystic Heaven Guards the Peaks — FORÊ Blessing Seal B01
    parts = re.split(r"\s*·\s*", title, maxsplit=1)
    zh = parts[0].strip() if parts else ""
    en_name = ""
    if len(parts) > 1:
        en_name = re.split(r"\s+—\s+", parts[1])[0].strip()
    md = re.search(r'<meta name="description" content="(.*?)"', raw, re.S)
    desc = html.unescape(md.group(1)) if md else ""
    # 取故事正文首段（section.story 里第一个 <p>，不是 meta description）
    body = re.search(r'<section class="story">.*?<p[^>]*>(.*?)</p>', raw, re.S)
    lead = html.unescape(re.sub(r"<[^>]+>", "", body.group(1))).strip() if body else desc
    # 按完整句子截取，避免半句
    sents = re.split(r"(?<=[.!?])\s+", lead)
    acc = ""
    for s in sents:
        trial = (acc + " " + s).strip()
        if len(trial) > 190:
            break
        acc = trial
    lead = acc or sents[0]
    return {"code": code, "zh": zh, "en": en_name, "desc": desc, "lead": lead}


def wrap(text, font, max_w, draw):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def is_cjk(ch):
    return "\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f" or "\uff00" <= ch <= "\uffef"


def _font_for(ch, size):
    return cn(size) if is_cjk(ch) else en(size)


def mixed_len(draw, text, size):
    return sum(draw.textlength(c, font=_font_for(c, size)) for c in text)


def wrap_mixed(draw, text, size, max_w):
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        w = draw.textlength(ch, font=_font_for(ch, size))
        if mixed_len(draw, cur, size) + w > max_w and cur:
            idx = cur.rfind(" ")
            if idx > 2:
                lines.append(cur[:idx])
                cur = cur[idx + 1:] + ch
            else:
                lines.append(cur)
                cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def draw_mixed(draw, cx, y, text, size, fill):
    """中英混排，按 cx 居中，逐字选字体。"""
    total = mixed_len(draw, text, size)
    x = cx - total / 2
    for ch in text:
        f = _font_for(ch, size)
        draw.text((x, y), ch, font=f, fill=fill)
        x += draw.textlength(ch, font=f)


def make_pin(code, index, total, out_path, story=None):
    info = parse_seal(code)
    if story:
        info["lead"] = story
    img = paper_texture()
    d = ImageDraw.Draw(img)

    # 双线画框
    d.rectangle([46, 46, W - 46, H - 46], outline=GOLD, width=2)
    d.rectangle([58, 58, W - 58, H - 58], outline=(176, 138, 62, 90), width=1)

    # 顶部品牌
    spaced(d, (W / 2, 108), "FORÊ", en(58), VERM, tracking=14, anchor="mm")
    spaced(d, (W / 2, 168), "BLESSING SEAL", en(20), GOLD, tracking=9, anchor="mm")
    spaced(d, (W / 2, 200), f"Nº {index:03d} / {total}", en(18), MUTED, tracking=5, anchor="mm")

    # 竖排四字
    chars = info["zh"][:4] if info["zh"] else "福"
    f_big = cn(140)
    gap = 14
    total_h = 0
    for ch in chars:
        bb = d.textbbox((0, 0), ch, font=f_big)
        total_h += (bb[3] - bb[1]) + gap
    top = 280
    vertical_text(img, d, chars, f_big, VERM, W / 2, top, gap)

    # 英文名
    f_en = en(56)
    y = top + total_h + 44
    for line in wrap(info["en"] or "", f_en, 760, d):
        d.text((W / 2, y), line, font=f_en, fill=INK, anchor="ma")
        y += 66

    # 分隔金线
    y += 16
    d.line([(W / 2 - 90, y), (W / 2 + 90, y)], fill=GOLD, width=2)

    # 故事首句（中英混排，最多 3 行）
    y += 34
    body_size = 25
    lead = info["lead"] or ""
    lines = wrap_mixed(d, lead, body_size, 700)
    if len(lines) > 3:
        lines = lines[:3]
        lines[-1] = lines[-1].rstrip(".,;: ") + "…"
    for line in lines:
        draw_mixed(d, W / 2, y, line, body_size, (58, 46, 35))
        y += 38

    # 底部 CTA（固定位置，与正文不重叠）
    by = H - 240
    d.line([(W / 2 - 90, by), (W / 2 + 90, by)], fill=GOLD, width=2)
    spaced(d, (W / 2, by + 48), "FORERUI.COM", en(34), VERM, tracking=6, anchor="mm")
    d.text((W / 2, by + 106), "Where Science Ends, Mystery Begins.", font=en(22), fill=MUTED, anchor="ma")
    d.text((W / 2, by + 146), "科学的尽头是玄学", font=cn(25), fill=GOLD, anchor="ma")

    img.save(out_path, "JPEG", quality=92, subsampling=0, optimize=True)
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--code")
    ap.add_argument("--index", type=int, default=1)
    ap.add_argument("--total", type=int, default=124)
    ap.add_argument("--out")
    ap.add_argument("--batch", help="起始序号列表，如 1,2,3")
    ap.add_argument("--outdir", default="/tmp/pins")
    a = ap.parse_args()

    codes = sorted(d for d in os.listdir(os.path.join(ROOT, "seal")) if os.path.isdir(os.path.join(ROOT, "seal", d)))

    if a.batch:
        os.makedirs(a.outdir, exist_ok=True)
        idxs = [int(x) for x in a.batch.split(",")]
        for i in idxs:
            if i < 1 or i > len(codes):
                continue
            code = codes[i - 1]
            out = os.path.join(a.outdir, f"{i:03d}_{code}.jpg")
            info = make_pin(code, i, len(codes), out)
            print(i, code, info["zh"], "|", info["en"], "->", out)
        return

    if not a.code:
        sys.exit("需要 --code 或 --batch")
    out = a.out or f"/tmp/{a.code}_pin.jpg"
    info = make_pin(a.code, a.index, a.total, out)
    print(info["zh"], "|", info["en"], "->", out)


if __name__ == "__main__":
    main()
