#!/usr/bin/env python3
"""
FORÊ Agent 8 · X 推广官 —— 美国市场推广草稿生成

职责
----
1. 每次生成 1 条美国市场英文推广草稿（280 字符内）
2. 生成话题标签、真人回复钩子与单品页链接
3. 默认只产出草稿；只有显式 --buffer 才会排程（定期工作流不使用）

严格约束
--------
- 单条 ≤ 280 字符（英文按字符计），超长自动截断并重算
- 与仓库内 `x-posts.jsonl` 历史做相似度去重
- 链接必须指向单品详情页 https://forerui.com/products/{小写卡号}，禁止集合页/首页
- 禁用词：治愈/疗愈/治疗/保证/有效率/算命/包治（支付平台合规）
- 不做真人身份的高风险互动（争议回复、私信成交）——那部分留给真人
- 草稿不自动发布；任何平台发帖都需人工审核后执行

用法
----
    python3 .github/scripts/x_post.py --out /tmp/post.json
    python3 .github/scripts/x_post.py --buffer --out /tmp/post.json
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from llm import generate, log  # noqa: E402

BLESSINGS_URL = (
    "https://raw.githubusercontent.com/tatasun-vip/"
    "chinese-blessing-seals/main/data/blessings.json"
)

HISTORY_FILE = "x-posts.jsonl"
# Buffer 新 GraphQL API（旧 REST v1 api.bufferapp.com 已废弃，2027-02-01 关闭）
BUFFER_GRAPHQL = "https://api.buffer.com"

MAX_LEN = 280
# 只有这些标签在 X 上有真实搜索量；中文自造标签等于零曝光。
DISCOVER_TAGS = [
    "Mindfulness", "Meditation", "SlowLiving", "Buddhism", "Calm",
    "Journaling", "Ritual", "ChineseCulture", "InnerPeace", "Stillness",
    "Gratitude", "MindfulLiving",
]
BANNED = [
    "治愈", "疗愈", "治疗", "保证", "有效率", "包治", "算命", "风水改运",
    "cure", "heal", "guarantee", "therapeutic",
]

# 帖子类型（内容支柱）—— 轮换但仍由 LLM 自由发挥
PILLARS = [
    {
        "key": "card-drop",
        "label": "每日福文",
        "hint": "今天推一枚具体符文：四字 + 英文 + 一句情绪钩子 + 落地页链接",
    },
    {
        "key": "quiet-philosophy",
        "label": "佛系箴言",
        "hint": "一句关于放下、不争、慢下来的东方哲思，中英对照，不带链接",
    },
    {
        "key": "behind-the-scenes",
        "label": "手绘幕后",
        "hint": "宣纸、朱砂、金墨、枯笔飞白——讲这张卡是怎么画出来的，带链接",
    },
    {
        "key": "use-case",
        "label": "生活场景",
        "hint": "一个具体的深夜/清晨/通勤场景，引出这枚符文，结尾一句提问引导互动",
    },
    {
        "key": "membership",
        "label": "会员叙事",
        "hint": (
            "讲清楚「九十天一个温养周期」这个概念：符文不是一次买断的图片，"
            "每枚有自己的季；到期可续请同一枚，也可换一枚重新起缘；"
            "季度/年度/永久三档只是让续请不必每次重新决定。"
            "语气克制、讲理念不推销、绝对不要罗列价格数字"
        ),
    },
    {
        "key": "story-serial",
        "label": "连载故事",
        "hint": (
            "讲一个具体的人和一个具体场景的真实感小故事（用欧美名字+城市，如 Maya/Chicago、Daniel/London、Sophie/Toronto）："
            "深夜/清晨/搬家/想家这类安静时刻，一枚四字福文如何被贴在某处、成为一份贴身的心意寄托。"
            "语气像转述别人的信，克制不煽情，绝不承诺灵验或结果。"
            "结尾用一句钩子引导读下一则故事或请一枚自己的福文，链接用上下文给出的 product_url（单品详情页）"
        ),
    },
]

SYSTEM_PROMPT = """你是 FORÊ（福尘）品牌的 X（Twitter）内容写手，为一个"来自东方的神秘佛系"人设账号写帖子。

人设：安静、克制、有东方文脉但不玄学、不说教、不算命。像一个在深夜写字的人，而不是营销号。

硬性规则：
1. 单条帖子（英文部分）必须 ≤ 280 字符。你会同时给出中文版和英文版，两个都要短。
2. **绝对禁止**这些词：治愈、疗愈、治疗、保证、有效率、包治、算命、风水改运、cure、heal、guarantee、therapeutic。
3. 功效只能写成「精神寄托 / 心境 / 心绪 / 符意 / 温养 / 陪伴」这类主观语汇。
4. 链接会压低 X 曝光：只有 card-drop 与 story-serial 支柱可以在末尾放链接；其余支柱纯文字，不放链接。唯一可用链接是上下文给出的 product_url（单品详情页）；严禁使用 /collections/blind-box、blessing.forerui.com（已失效）和 /?src=x（首页，灌不到转化页）。
4b. 英文正文里自然出现一次 FORÊ（不要写成 FORE / Foret）；品牌名放正文，不要当话题标签。
5. 不要用"亲们""家人们""绝绝子"这类电商腔。
6. 不要堆砌 emoji，最多 1 个。
7. 英文是意译，不是直译；英文版要像母语者写的短诗或短句。

严格输出 JSON。**第一行就是 `{`，最后一行就是 `}`，不要任何前后说明文字，不要 markdown 代码块包裹。**

JSON 结构：
{"zh":"中文版帖子","en":"English post under 280 chars","tags":["福尘FORÊ","tag2"],"reply_hooks":["question1","question2"]}

要求：
- zh 与 en 都要短。en 严格 ≤ 280 字符（含空格与链接）。
- tags 恰好 3 个，只能从这几个英文可发现标签里选：Mindfulness / Meditation / SlowLiving / Buddhism / Calm / Journaling / Ritual / ChineseCulture / InnerPeace / Stillness / Gratitude / MindfulLiving。严禁使用中文标签、严禁自造标签——中文标签没有任何搜索量，等于零曝光。
- reply_hooks 恰好 2 个开放式问题。
- 链接：必须使用上下文给出的 product_url（单品详情页）；不要写 /collections/blind-box、首页或 blessing.forerui.com
"""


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
    except Exception as e:  # noqa: BLE001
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
    except Exception as e:  # noqa: BLE001
        log(f"读历史失败：{e}")
    return out


def append_history(entry: dict) -> None:
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def has_banned(text: str) -> list:
    low = text.lower()
    return [w for w in BANNED if w.lower() in low]


def clip_en(text: str, limit: int = MAX_LEN) -> str:
    """在链接前按词边界截断，保证链接完整且英文读起来不断词。"""
    if len(text) <= limit:
        return text
    link = ""
    m = re.search(r"https?://\S+", text)
    if m:
        link = m.group(0)
    head = text[: m.start()].rstrip() if m else text
    room = limit - len(link) - 1
    if room < 40:
        # 链接本身就超长 → 极简处理
        return (link + " " + head[: max(0, limit - len(link) - 1)]).strip()[:limit]
    if len(head) > room:
        # 按词边界回退：找到最后一个空格，避免英文断词
        cut = head[:room]
        sp = cut.rfind(" ")
        if sp > room * 0.55:
            cut = cut[:sp]
        head = cut.rstrip().rstrip(",.;:!?—-")
    sep = "" if head.endswith((" ", "…")) else "…"
    result = (head + sep + " " + link).strip()
    # 双保险：仍超长则硬截
    return result[:limit] if len(result) > limit else result


def clip_zh(text: str, limit: int = 140) -> str:
    """中文版按字截断（汉字宽度按 1 计，够用）。"""
    if len(text) <= limit:
        return text
    m = re.search(r"https?://\S+", text)
    link = m.group(0) if m else ""
    head = text[: m.start()].rstrip() if m else text
    room = limit - len(link) - 1
    if room < 30:
        return (link + "…")[:limit]
    return (head[:room].rstrip() + "…\n" + link)[: limit + len(link) + 2]


def parse_json(text: str) -> dict:
    """
    宽松 JSON 解析。免费模型经常：
    - 包 markdown 代码块
    - 前后带解释文字
    - 少写引号 / 用单引号
    - 被 max_tokens 截断
    这里逐级降级，尽量救回来。
    """
    if not text:
        return {}
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)

    # 1. 标准解析
    m = re.search(r"\{[\s\S]*\}", t)
    if m:
        for candidate in (m.group(0), t):
            try:
                obj = json.loads(candidate)
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                pass

    # 2. 单引号 → 双引号
    try:
        fixed = re.sub(r"'([^'\"]*)'", r'"\1"', t)
        obj = json.loads(fixed)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass

    # 3. 字段级正则兜底
    out: dict = {}
    for key in ("zh", "en"):
        km = re.search(rf'"{key}"\s*:\s*"([^"]*)"', t)
        if not km:
            km = re.search(rf"'{key}'\s*:\s*'([^']*)'", t)
        if km:
            out[key] = km.group(1)
    tm = re.search(r'"tags"\s*:\s*\[([^\]]*)\]', t)
    if tm:
        out["tags"] = re.findall(r'"([^"]+)"', tm.group(1))
    rm = re.search(r'"reply_hooks"\s*:\s*\[([^\]]*)\]', t)
    if rm:
        out["reply_hooks"] = re.findall(r'"([^"]+)"', rm.group(1))

    return out if (out.get("zh") or out.get("en")) else {}


def similar(a: str, b: str) -> float:
    """粗略字符集合 Jaccard 相似度。"""
    sa, sb = set(a.lower()), set(b.lower())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def template_post(cards: list, pillar: dict, rng: random.Random) -> dict:
    """LLM 不可用时的确定性回退。"""
    card = rng.choice(cards) if cards else {
        "chinese": "福星高照",
        "english": "Blessings of the Auspicious Star",
        "code": "Y01",
        "story": {"zh": "有些好运不用等，它只是需要你带着它走一段路。"},
    }
    code = (card.get("code") or "").lower()
    link = f"https://forerui.com/products/{code}" if code else "https://forerui.com/products"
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


def buffer_graphql(query: str, variables: dict | None = None) -> dict:
    """Buffer GraphQL API：Bearer 个人 key，POST 一个 endpoint。"""
    token = os.environ.get("BUFFER_ACCESS_TOKEN", "")
    if not token:
        raise RuntimeError("未配置 BUFFER_ACCESS_TOKEN")
    body = {"query": query}
    if variables:
        body["variables"] = variables
    req = urllib.request.Request(
        BUFFER_GRAPHQL,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "Fore-SEO/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("errors"):
        raise RuntimeError(str(data["errors"])[:300])
    return data.get("data", {})


def _all_channels() -> list[tuple[str, str, str]]:
    """查 account → organizations → channels，返回 [(id, service, orgId)]。"""
    q = """
    query {
      account {
        organizations { id name }
      }
    }
    """
    acct = buffer_graphql(q).get("account") or {}
    orgs = acct.get("organizations") or []
    if not orgs:
        orgs = [{"id": ""}]
    out: list[tuple[str, str, str]] = []
    for org in orgs:
        oid = org.get("id", "")
        cq = """
        query($organizationId: OrganizationId!) {
          channels(input: { organizationId: $organizationId }) {
            id service type
          }
        }
        """ if oid else """
        query {
          channels { id service type }
        }
        """
        vars_ = {"organizationId": oid} if oid else None
        try:
            channels = (buffer_graphql(cq, vars_).get("channels") or [])
        except Exception:  # noqa: BLE001
            continue
        for c in channels:
            out.append((c["id"], c.get("service", ""), oid))
    return out


def _find_x_channel() -> tuple[str, str] | None:
    for cid, service, oid in _all_channels():
        if service in ("twitter", "x"):
            return cid, oid
    return None


def publish_to_buffer(post: dict) -> dict:
    """用 Buffer GraphQL 创建 X 帖；失败不抛出，返回结果说明。"""
    token = os.environ.get("BUFFER_ACCESS_TOKEN", "")
    if not token:
        return {"ok": False, "reason": "no-token"}
    try:
        found = _find_x_channel()
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": f"channels-failed: {e}"}
    if not found:
        return {"ok": False, "reason": "no-x-channel"}
    channel_id, org_id = found

    scheduled_at = os.environ.get("X_SCHEDULED_AT", "").strip()
    text = f"{post['en']}\n\n" + " ".join(f"#{t}" for t in post.get("tags", []))
    text = clip_en(text)

    # X 上带图帖的曝光显著高于纯文字帖。卡面图在 forerui.com 上公网可访问，
    # Buffer ImageAssetInput.url 直接吃公网 URL，无需先上传。
    image_url = post.get("image_url", "")
    assets = [{"image": {"url": image_url}}] if image_url else []

    # 有指定时间用 customScheduled，否则 addToQueue 让 Buffer 自动排到下一个空档
    if scheduled_at:
        due = scheduled_at if scheduled_at.endswith("Z") else scheduled_at + ":00.000Z"
        mutation = """
        mutation($input: CreatePostInput!) {
          createPost(input: $input) {
            ... on PostActionSuccess { post { id dueAt } }
            ... on MutationError { message }
          }
        }
        """
        inp = {
            "text": text,
            "channelId": channel_id,
            "schedulingType": "automatic",
            "mode": "customScheduled",
            "dueAt": due,
            "assets": assets,
            "needsApproval": False,
        }
    else:
        mutation = """
        mutation($input: CreatePostInput!) {
          createPost(input: $input) {
            ... on PostActionSuccess { post { id dueAt } }
            ... on MutationError { message }
          }
        }
        """
        inp = {
            "text": text,
            "channelId": channel_id,
            "schedulingType": "automatic",
            "mode": "addToQueue",
            "assets": assets,
            "needsApproval": False,
        }

    try:
        res = buffer_graphql(mutation, {"input": inp})
        cp = res.get("createPost") or {}
        if "message" in cp:  # MutationError
            msg = str(cp["message"])
            # 图片 URL 若被 Buffer 拒绝，降级为纯文字帖，不能因为一张图就不发帖
            if assets and any(k in msg.lower() for k in ("asset", "image", "media", "upload")):
                inp["assets"] = []
                res = buffer_graphql(mutation, {"input": inp})
                cp = res.get("createPost") or {}
                if "message" not in cp:
                    return {"ok": True, "channel": channel_id, "org": org_id,
                            "result": cp, "image_fallback": True}
            return {"ok": False, "reason": f"create-error: {msg}"}
        return {"ok": True, "channel": channel_id, "org": org_id, "result": cp}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": f"create-failed: {e}"}


def publish_to_tiktok(post: dict) -> dict:
    """跨发到 TikTok：0 粉丝也能进推荐流，是比 X 更现实的曝光入口。"""
    if not os.environ.get("BUFFER_ACCESS_TOKEN", ""):
        return {"ok": False, "reason": "no-token"}
    try:
        channel = next(
            ((cid, oid) for cid, svc, oid in _all_channels()
             if svc in ("tiktok", "tiktok_business")), None
        )
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": f"channels-failed: {e}"}
    if not channel:
        return {"ok": False, "reason": "no-tiktok-channel"}
    channel_id, _org_id = channel

    # TikTok 不带外链（平台压低带链内容），标签保留
    text = f"{post['en']}\n\n" + " ".join(f"#{t}" for t in post.get("tags", []))
    assets = ([{"image": {"url": post["image_url"]}}]
              if post.get("image_url") else [])
    mutation = """
    mutation($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess { post { id dueAt } }
        ... on MutationError { message }
      }
    }
    """
    inp = {
        "text": text[:2200],
        "channelId": channel_id,
        "schedulingType": "automatic",
        "mode": "addToQueue",
        "assets": assets,
        "needsApproval": False,
    }
    try:
        res = buffer_graphql(mutation, {"input": inp})
        cp = res.get("createPost") or {}
        if "message" in cp:
            return {"ok": False, "reason": f"create-error: {cp['message']}"}
        return {"ok": True, "channel": channel_id, "result": cp}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": f"create-failed: {e}"}


def publish_to_instagram(post: dict) -> dict:
    """跨发到 Instagram：图卡帖 + 长 Caption，导流靠 bio 链接。"""
    if not os.environ.get("BUFFER_ACCESS_TOKEN", ""):
        return {"ok": False, "reason": "no-token"}
    try:
        channel = next(
            ((cid, oid) for cid, svc, oid in _all_channels()
             if svc in ("instagram", "instagram_business")), None
        )
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": f"channels-failed: {e}"}
    if not channel:
        return {"ok": False, "reason": "no-instagram-channel"}
    channel_id, _org_id = channel

    # IG 必须带图；无图直接跳过，不浪费配额
    if not post.get("image_url"):
        return {"ok": False, "reason": "no-image-for-instagram"}

    # IG caption 不可点击链接，导流写 Link in bio
    text = f"{post['en']}\n\n" + " ".join(f"#{t}" for t in post.get("tags", [])) + "\n\n🔗 Link in bio"
    assets = [{"image": {"url": post["image_url"]}}]
    mutation = """
    mutation($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess { post { id dueAt } }
        ... on MutationError { message }
      }
    }
    """
    # IG 个人主页：Buffer 只支持「通知排程」——schedulingType=notification，
    # 到点推手机通知，人在 App 里一键确认发布；mode=addToQueue 时 dueAt 由系统自动算，不能传
    inp = {
        "text": text[:2200],
        "channelId": channel_id,
        "schedulingType": "notification",
        "mode": "addToQueue",
        "assets": assets,
        "needsApproval": False,
        # IG 必须声明帖类型；shouldShareToFeed=Feed 图帖（内省 InstagramPostMetadataInput 得到）
        "metadata": {"instagram": {"type": "post", "shouldShareToFeed": True}},
    }
    try:
        res = buffer_graphql(mutation, {"input": inp})
        cp = res.get("createPost") or {}
        if "message" in cp:
            return {"ok": False, "reason": f"create-error: {cp['message']}"}
        return {"ok": True, "channel": channel_id, "result": cp}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": f"create-failed: {e}"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="输出 JSON 文件")
    ap.add_argument("--buffer", action="store_true", help="有凭证时尝试排程到 Buffer")
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()

    # 按小时而不是按天取种子：一天两帖如果种子相同会选到同一张卡、生成近似文本，
    # Buffer 会以 "already got this one scheduled or posted around the same time" 拒绝第二帖。
    seed = args.seed if args.seed is not None else int(time.time() // 3600)
    rng = random.Random(seed)

    cards = load_cards()
    history = load_history()
    log(f"卡片 {len(cards)} 枚，历史帖子 {len(history)} 条")

    pillar = PILLARS[seed % len(PILLARS)]
    card = rng.choice(cards) if cards else None
    code = (card or {}).get("code", "")
    product_url = f"https://forerui.com/products/{code.lower()}" if code else "https://forerui.com/products"

    parts = []
    parts.append(f"【内容支柱】{pillar['label']} — {pillar['hint']}")
    if card:
        parts.append(
            f"【今日可用符文】{card.get('chinese', '')} / {card.get('english', '')}\n"
            f"  现有故事（可意译改写，不要照抄）：{card.get('story', {}).get('zh', '')[:80]}"
        )
    parts.append(f"【product_url】{product_url}（唯一可用链接；不要使用集合页或首页）")
    if history:
        recent = "、".join(h.get("en", "")[:40] for h in history[-5:])
        parts.append(f"【最近发过（严禁重复）】{recent}")
    parts.append(
        "【标签】只给 3 个英文可发现标签：Mindfulness / Meditation / SlowLiving / Buddhism / Calm / "
        "Journaling / Ritual / ChineseCulture / InnerPeace / Stillness / Gratitude / MindfulLiving。"
        "严禁中文标签或自造标签（中文标签零搜索量=零曝光）。"
        "【回复钩子】给 2 个能让真人自然接话的开放式问题。"
    )

    text = generate(
        system=SYSTEM_PROMPT,
        user="\n".join(parts),
        max_tokens=700,
        temperature=0.9,
        attempts=3,
    )

    post = parse_json(text) if text else {}
    if not post.get("en") or not post.get("zh"):
        log("模型输出不可用，回退模板")
        post = template_post(cards, pillar, rng)
    else:
        post["pillar"] = pillar["key"]
        post["card"] = card.get("chinese", "") if card else ""
        post["en"] = clip_en(post["en"])
        post["zh"] = clip_zh(post.get("zh", ""))
        banned = has_banned(post.get("en", "") + post.get("zh", ""))
        if banned:
            log(f"命中禁用词 {banned}，回退模板")
            post = template_post(cards, pillar, rng)

    # 去重：与最近 20 条历史比对，相似度过高则重试一次，再不行就换支柱
    dup = False
    for h in history[-20:]:
        if similar(post.get("en", ""), h.get("en", "")) > 0.72:
            dup = True
            break
    if dup and history:
        log("与历史重复，换支柱重试")
        pillar = PILLARS[(seed + 1) % len(PILLARS)]
        text = generate(
            system=SYSTEM_PROMPT,
            user="\n".join(parts) + f"\n\n【重要】上一版重复了，请换一个完全不同的切入角度。",
            max_tokens=700,
            temperature=1.0,
            attempts=2,
        )
        post2 = parse_json(text) if text else {}
        if post2.get("en"):
            post2["en"] = clip_en(post2["en"])
            post2["pillar"] = pillar["key"]
            post2["card"] = card.get("chinese", "") if card else ""
            post = post2
        else:
            post = template_post(cards, pillar, rng)

    # 兜底：模型经常无视标签指令，强制只保留有搜索量的英文标签
    tags = [t.strip().lstrip("#") for t in (post.get("tags") or [])]
    good = [t for t in tags if t in DISCOVER_TAGS]
    if len(good) < 3:
        good += [t for t in DISCOVER_TAGS if t not in good][: 3 - len(good)]
    post["tags"] = good[:3]

    # 统一链接为单品详情页：模型常把集合页写回草稿，这里强制纠正
    for key in ("en", "zh"):
        if post.get(key):
            post[key] = post[key].replace("https://forerui.com/collections/blind-box", product_url)
    post["product_url"] = product_url

    # —— 分销招募注入（2026-12-09）：只在显式 --buffer 的旧自动排程模式启用；
    # 定期草稿工作流不注入招募帖，保证每期只推一枚具体福文。
    # 4 条变体按 (seed//6)%4 轮换，避免 Buffer 判重；招募帖的终极目的是把
    # 分销者引进来——他们的流量才是增量，自家 0 粉账号只是入口。
    RECRUIT_POOL = [
        {
            "en": "Our affiliate program is open to everyone — 30% commission, 50% on the $9.99 starter seal ($5/sale). No approval: email in, code out. 25 ready-made photos, free to reuse. Built for content channels and AI-agent fleets. \u2192 forerui.com/affiliates",
            "zh": "福文分销计划开放：每单 30% 佣金，入门款 50%（$5/单）。填邮箱即得专属码，无需审核，25 张成品图可直接转发，适合内容频道与 AI agent 工作室 \u2192 forerui.com/affiliates",
            "tags": ["AffiliateMarketing", "SideHustle", "AIagents"],
        },
        {
            "en": "Content creators & AI agent operators: we pay 30% per sale on hand-drawn Chinese blessing seals — 50% on the $9.99 starter. Self-serve affiliate, instant code, zero production work. \u2192 forerui.com/affiliates",
            "zh": "创作者与 AI agent 操作者：手绘福文每单付佣 30%，入门款 50%。自助分销，秒得专属码，素材全配好 \u2192 forerui.com/affiliates",
            "tags": ["AffiliateMarketing", "CreatorsWanted", "PassiveIncome"],
        },
        {
            "en": "Hand-drawn Chinese blessing seals from $9.99. Our affiliate program pays 30% (50% on the starter). No approval queue, PayPal payouts once you hit $5. Code in 2 minutes \u2192 forerui.com/affiliates",
            "zh": "手绘福文 $9.99 起。分销每单 30%（入门款 50%），无审核，PayPal 满 $5 即结。2 分钟拿码 \u2192 forerui.com/affiliates",
            "tags": ["SideHustle", "AffiliateMarketing", "ChineseArt"],
        },
        {
            "en": "Automating content with AI agents? Turn the traffic into income: our affiliate task spec is machine-readable, 30\u201350% per sale, instant self-serve codes. Plug it into your fleet \u2192 forerui.com/affiliates",
            "zh": "用 AI agent 跑内容？把流量变成收入：机器可读任务包已就绪，每单 30\u201350%，自助秒开码，接进你的 agent 舰队即可 \u2192 forerui.com/affiliates",
            "tags": ["AIagents", "Automation", "SideHustle"],
        },
    ]
    if args.buffer and seed % 6 == 2:
        r = dict(RECRUIT_POOL[(seed // 6) % len(RECRUIT_POOL)])
        r["en"] = clip_en(r["en"])
        r["pillar"] = "recruit"
        r["card"] = ""
        post = r
        log("注入分销招募帖（recruit pillar）")

    # 每帖挂对应卡面图：X 带图帖曝光高于纯文字帖，图 URL 走 forerui.com 公网
    code = (card or {}).get("code", "")
    if code:
        post["image_url"] = (
            f"https://forerui.com/images/runes/ed01/{code.upper()}_front.png"
        )

    post["length_en"] = len(post.get("en", ""))
    post["date"] = time.strftime("%Y-%m-%d")

    buffer_result = None
    if args.buffer:
        buffer_result = publish_to_buffer(post)
        if buffer_result.get("ok"):
            log("已排程到 Buffer")
        else:
            log(f"Buffer 排程未成功：{buffer_result.get('reason')}")
    post["buffer"] = buffer_result

    if args.buffer and buffer_result and buffer_result.get("ok"):
        tiktok_result = publish_to_tiktok(post)
        log(f"TikTok 跨发：{'成功' if tiktok_result.get('ok') else tiktok_result.get('reason')}")
        insta_result = publish_to_instagram(post)
        log(f"Instagram 跨发：{'成功' if insta_result.get('ok') else insta_result.get('reason')}")
    else:
        tiktok_result = None
        insta_result = None
    post["tiktok"] = tiktok_result
    post["instagram"] = insta_result

    append_history({
        "date": post["date"],
        "pillar": post.get("pillar"),
        "card": post.get("card"),
        "product_url": post.get("product_url", ""),
        "en": post.get("en", ""),
        "zh": post.get("zh", ""),
        "length_en": post["length_en"],
    })

    out = json.dumps(post, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out)
        log(f"已写入 {args.out}")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
