# -*- coding: utf-8 -*-
r"""生成站点.py —— TT-海外 的主执行体。

零新增依赖: 只用标准库 + 已装的 PyYAML / Jinja2。不碰浏览器、不起进程、不加注册表项。
铁律: 文章里的每一个参数都必须来自 data\products.yaml, 生成器不编造事实。
      产品事实缺失时宁可写 "we have not verified this" 也不填空话。

用法:
  C:\Anaconda3\python.exe 生成站点.py            # 全量生成
  C:\Anaconda3\python.exe 生成站点.py --limit 3   # 只出前 3 篇(按 priority)
"""
import hashlib, json, re, shutil, sys, random, datetime as dt
from html import escape as hesc
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
TPL = ROOT / "templates"
SITE = ROOT / "site"
LOGS = ROOT / "logs"


def load(name):
    with open(DATA / name, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_cfg():
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def lc(s):
    """句中使用时首字母小写, 但专有名词(含大写第二字母的缩写)保持原样。"""
    s = (s or "").strip()
    if not s:
        return s
    if len(s) > 1 and s[1].isupper():
        return s
    return s[0].lower() + s[1:]


def natjoin(names):
    """三个以上用逗号并列, 最后一项前用 and。'A and B and C' 是机器味最重的一种写法。"""
    u"""三个以上用逗号并列, 最后一项前用 and。'A and B and C' 是机器味最重的一种写法。

    2026-12-04 修: 原来 >3 项那条分支把倒数第二项既塞进前半段的 join、又当成第二个
    占位符再插一遍, 于是 "a, b, c, c and d"。以前全站最多传 2~3 个名字, 这条分支是死代码;
    正文问句改成按轴生成后一次传 5~6 条, 才把它激活。"""""
    if len(names) <= 1:
        return names[0] if names else ""
    if len(names) == 2:
        return "%s and %s" % (names[0], names[1])
    return "%s and %s" % (", ".join(names[:-1]), names[-1])


def pick(seq, seed):
    """按 slug 做确定性随机: 同一篇文章每次生成句式一致, 不同文章之间不一致。
    这样避免整站读起来像同一句话换皮(降模板感, 借 TT-头条 的同类经验)。"""
    rng = random.Random(seed)
    return rng.choice(seq)


OPENERS = [
    "Every pricing page in this category promises the same three words: cinematic, effortless, unlimited. Two of them are a matter of opinion and one is not true.",
    "These tools look identical in a screenshot. They are not identical in a file explorer, and that is the only place the truth lives.",
    "The interesting question is not which one makes the prettiest single clip. It is which one you can still stand on the tenth clip of an afternoon, when the free balance is gone and the render queue is ahead of you.",
    "Most comparisons of these tools dissolve into feature lists copied off vendor pages. This one is shorter, and every line in it came out of a file we made.",
]

TRANSITIONS = [
    "Here is the part nobody puts in the comparison table.",
    "Now the number that actually decides it.",
    "Forget the feature list for a second. This is where they split:",
    "The practical difference is smaller than the marketing implies. It is still the whole argument:",
]

CLOSERS = [
    "One answer, if you want it: start on the free tier of whichever one gets the style you keep failing to get, and pay only after you hit its wall. You will hit it, usually on clip two.",
    "Do not buy a year. Buy one month, make the thing you have been putting off, and decide with receipts.",
    "They are all good at something. The tiebreaker is which limitation you are willing to live with for eight hours on a Tuesday.",
    "Twenty minutes on each, before a single dollar changes hands. That is genuinely the whole piece of advice.",
]

# 这些引导词后面接的是名词短语, 所以必须选能直接带宾语的写法。
# 反例: "Reach for it when stylised clips" - when 后面要有从句, 接名词就崩了。
VERDICT_LEADS = [
    "Best for",
    "Reach for it when you need",
    "Worth paying for if you need",
    "It wins on",
    "Choose it for",
]

# 短板句的引导语。这些是 verdict.weak_at 的固定前缀, 语气可以直接, 因为内容来自数据字段。
# weak_at 的值都是名词短语(如 "photorealistic long shots"), 所以引导语必须能直接带宾语,
# 并且用冒号断开 —— 否则会出现 "You will feel the limit at fast turnaround on free tier queues"
# 这种接不上也读不通的句子。
WEAK_LEADS = [
    "Where it lets you down",
    "Not built for",
    "It gives up on",
    "Where it loses",
    "Weaker at",
]


def fact_table(items, key, label):
    rows = [(p["name"], cell_value(p["facts"].get(key, ""))) for p in items]
    return rows


WORD = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five"}


def ran_products(products):
    u"""「我们真的用过哪几个」的唯一判据 = hands_on（合同里说"实测"的唯一凭据字段）。

    2026-12-07 踩的坑: 这个判据以前一律用 run_items(), 而 run_items 要求产品有
    poster 画面。语音工具没有画面, 于是 murf-vs-elevenlabs 的首屏大字写成
    "Nobody here has opened either one", 同页 masthead 却是 "hands-on verified" ——
    自己跟自己打架, 而且否掉了我们真做过的运行。画面归画面, 跑没跑归跑没跑。"""
    return [p for p in products if p.get("hands_on") or p.get("run")]


def pull_statement(products):
    u"""首屏那句大字只许说真做过的事(法律红线 2), 而且每个修饰词都要有出处。

    2026-12-03 实测: 这里原先钉死一句 "Same prompt, same day, same free account.
    Three different films.", 六个对比页里五个一家都没跑过, 两家的页面也照写 Three。
    2026-12-07 又踩一次: 判据错用 run_items(要求画面), 语音工具被算成"没跑过",
    与同页 hands-on verified 自相矛盾。现在按三个独立事实组句:
    跑没跑(hands_on) / 同不同一天(hands_on 或 fetched_at) / 同不同输入(prompt)。
    没有画面时, 就把"没有画面"这件事说出来, 不装作没跑过。"""
    n = len(products)
    ran = ran_products(products)
    shown = run_items(products)
    word = WORD.get(n, str(n))
    which = {1: "it", 2: "either one"}.get(n, "any of these")
    if len(ran) != n:
        if not ran:
            return ('<div class="pull"><p>Nobody here has opened %s.'
                    '<br><em>Everything below is read off their own pages, and dated.'
                    '</em></p></div>' % which)
        lead = ("We ran one of the %s named here." % word.lower() if len(ran) == 1
                else "We ran %d of the %s named here." % (len(ran), word.lower()))
        return ('<div class="pull"><p>%s<br><em>The rest is read off their own pages.'
                '</em></p></div>' % lead)

    days = set()
    for p in ran:
        d = str(p.get("hands_on") or p.get("fetched_at") or "")
        if d:
            days.add(d)
    prompts = [str((p.get("run") or {}).get("prompt") or "") for p in ran]
    prompts = [x for x in prompts if x]
    uniq = list(dict.fromkeys(prompts))
    same_day = len(days) == 1
    same_input = bool(uniq) and (len(uniq) == 1 or all(min(uniq, key=len) in x for x in uniq))
    video = all(p.get("category") == "ai_video" for p in products)
    noun = "films" if video else "outputs"

    if same_input and same_day:
        head = "Same prompt" if (video and len(uniq) == 1) else "Same script"
        return ('<div class="pull"><p>%s, same day, each on a free account.'
                '<br><em>%s different %s.</em></p></div>' % (head, word, noun))
    if same_input:
        return ('<div class="pull"><p>Same script, run on different days.'
                '<br><em>%s different %s - each one dated on this page.</em></p></div>'
                % (word, noun))
    if shown and len(shown) == n:
        lead = "Both ran here" if n == 2 else "All %s ran here" % word.lower()
        return ('<div class="pull"><p>%s on our own accounts.'
                '<br><em>Different inputs, so this page never claims one shared prompt.'
                '</em></p></div>' % lead)
    lead = "Both ran here" if n == 2 else "All %s ran here" % word.lower()
    tail = ("Neither hands us a frame - these tools give you sound, not pictures."
            if n == 2 else
            "None of them hands us a frame - these tools give you sound, not pictures.")
    return ('<div class="pull"><p>%s on our own free accounts.<br><em>%s</em></p></div>'
            % (lead, tail))


AXES = {
    "ai_video": [("free_tier", "Free tier"), ("watermark_on_free", "Watermark on free exports"),
                 ("max_clip", "Clip length"), ("paid_from", "Paid from"),
                 ("commercial_use", "Commercial use"), ("signature", "Known strength")],
    "editor": [("free_tier", "Free tier"), ("watermark_on_free", "Watermark on free exports"),
               ("max_clip", "Usage limit"), ("paid_from", "Paid from"),
               ("commercial_use", "Commercial use"), ("signature", "Known strength")],
    "ai_voice": [("free_tier", "Free tier"), ("max_clip", "How usage is metered"),
                 ("paid_from", "Paid from"), ("commercial_use", "Commercial use"),
                 ("signature", "Known strength")],
    "ai_avatar_video": [("free_tier", "Free tier"),
                        ("watermark_on_free", "Watermark on free exports"),
                        ("max_clip", "How usage is metered"), ("paid_from", "Paid from"),
                        ("commercial_use", "Commercial use"), ("signature", "Known strength")],
    "ai_app_builder": [("free_tier", "Free tier"), ("max_clip", "How usage is metered"),
                       ("paid_from", "Paid from"),
                       ("commercial_use", "Who owns what you build"),
                       ("signature", "Known strength")],
    "short_drama": [("free_tier", "Free tier"), ("creator_payout", "Creator payout published?"),
                    ("paid_from", "Paid from"),
                    ("commercial_use", "Licence to re-use clips"),
                    ("signature", "Known strength")],
}

# 同一批轴在正文里要用问句说一遍。短语和轴一一对应, 所以正文永远不会和表格打架
# (以前正文硬写"whether the export carries a logo", 语音页和短剧页也在说这句)。
AXIS_PHRASE = {
    "free_tier": "what you get for free",
    "watermark_on_free": "whether the export carries a logo",
    "max_clip": "how the usage meter is drawn",
    "creator_payout": "whether a creator payout is published at all",
    "paid_from": "what you pay the first time you want more",
    "commercial_use": "what you are allowed to publish",
    "signature": "what it is genuinely for",
}


def axes_for(products):
    u"""行的取舍看这一页出现过的所有品类, 标签看第一个产品的品类。

    这样 pixverse-vs-hailuo-vs-kling 那面招牌页一个字不动, 语音页不再出现
    "水印"这一行(这个概念对 TTS 不存在, 画个破折号等于假装它存在但我们没查),
    混合页(capcut+pixverse)取两家轴的并集, 标签按主页品类。"""
    cats = []
    for p in products:
        c = p.get("category") or "ai_video"
        if c not in cats:
            cats.append(c)
    labels = dict(AXES.get(cats[0], AXES["ai_video"]))
    keys = [k for k, _ in AXES.get(cats[0], AXES["ai_video"])]
    for c in cats[1:]:
        for k, lab in AXES.get(c, []):
            if k not in keys:
                keys.append(k)
                labels.setdefault(k, lab)
    return [(k, labels[k]) for k in keys]


def build_comparison(topic, products, cfg, seed):
    names = [p["name"] for p in products]
    parts = []
    parts.append("<p>%s</p>" % opener(products, seed))
    ax = axes_for(products)
    parts.append("<p>%s are the names that come up most often, and they are not the same tool. "
                 "We compared them on the %d things people actually get stuck on: %s.</p>"
                 % (natjoin(names), len(ax), natjoin([AXIS_PHRASE[k] for k, _ in ax])))
    parts.append(pull_statement(products))

    parts.append("<h2>Side-by-side</h2>")
    rows = []
    for key, label in ax:
        cells = []
        for p in products:
            cells.append('<td data-col="%s">%s</td>' % (p["name"], short(p, key)))
        rows.append("<tr><th scope=row>%s</th>%s</tr>" % (label, "".join(cells)))
    # 图例只解释这一页真出现过的标记。没有 Not applicable 的页面(招牌页)不该
    # 花一整句去解释读者永远不会看到的符号 —— 表注也是版面。
    legend = ""
    if any('class="na"' in r for r in rows):
        legend = (" <b>" + NA_TEXT + "</b> is a different answer: that question "
                  "does not exist for this kind of tool.")
    parts.append('<table><caption>Short answers only. The long version of each measurement sits in the '
                 'sections below, and the raw readings sit in the receipts. <b>' + DASH + '</b> means we have '
                 'no confirmed number for it: we did not run that tool, or the vendor page does not state '
                 'it. We do not invent one.' + legend + '</caption>'
                 '<thead><tr><th></th>%s</tr></thead><tbody>' %
                 "".join("<th scope=col>%s</th>" % n for n in names))
    parts.extend(rows)
    parts.append("</tbody></table>")

    parts.append("<h2>%s</h2>" % (" vs ".join(names)))
    for p in products:
        parts.append("<h3>%s</h3>" % p["name"])
        parts.append("<p>%s</p>" % unconfirmed_text(p["facts"].get("signature", ""), p.get("fetched_at")))
        parts.append('<p class="lead"><b>%s</b> %s.</p>' %
                     (pick(VERDICT_LEADS, seed + 20 + sum(ord(ch) for ch in p["id"]) % 7),
                      lc(p["verdict"]["best_for"])))
        parts.append('<p class="weak"><b>%s</b> %s</p>' %
                     (pick(WEAK_LEADS, seed + 31 + sum(ord(ch) for ch in p["id"]) % 5),
                      lc(p["verdict"]["weak_at"]).rstrip(".")))
        parts.append(affiliate_block(p, cfg))

    # 两两对撞的意图（如 "elevenlabs vs speechify"）常常落在三向页上。
    # 与其为它开一页跟现有页 90% 重复（自我蚕食），不如在现有页里给一段
    # 只回答这两家的话。内容来自 topics.yaml, 生成器不写死任何产品名。
    note = (topic.get("pair_note") or {}) if isinstance(topic.get("pair_note"), dict) else {}
    if note:
        parts.append("<h2>%s</h2>" % note["h2"])
        for para in note.get("body") or []:
            parts.append("<p>%s</p>" % para)
    parts.append("<h2>So which one?</h2>")
    parts.append("<p>%s</p>" % pick(TRANSITIONS, seed + 2))
    for p in products:
        parts.append("<ul><li><b>%s</b> &mdash; %s</li></ul>" % (p["name"], p["verdict"]["best_for"]))
    parts.append("<p>%s</p>" % closer(products, seed))
    return "\n".join(parts)


def build_best(topic, products, cfg, seed):
    parts = []
    parts.append("<p>%s</p>" % opener(products, seed))
    parts.append("<p>We ranked these on one narrow question: can you export something usable without paying. "
                 "Everything else is a tiebreaker.</p>")
    parts.append("<h2>The short list</h2><ol>")
    for p in products:
        parts.append("<li><b>%s</b> &mdash; %s. %s</li>" % (
            p["name"],
            ("No watermark on free exports" if p["facts"].get("watermark_on_free") is False
             else "Free exports carry a watermark"),
            p["verdict"]["best_for"]))
    parts.append("</ol>")
    parts.append("<h2>Comparison table</h2><table><caption>Watermark column read off our own exported "
                 "files where we ran the tool, and off the vendor&#39;s pages otherwise. <b>" + DASH +
                 "</b> means we have no confirmed number and we are not going to guess one.</caption>"
                 "<thead><tr><th></th><th>Watermark on free</th><th>Paid from</th><th>Best for</th></tr></thead><tbody>")
    for p in products:
        w = cell_value(p["facts"].get("watermark_on_free", ""))
        w = "No" if w is False else ("Yes" if w is True else w)
        parts.append('<tr><th scope=row>%s</th><td data-col="Watermark on free">%s</td>'
                     '<td data-col="Paid from">%s</td><td data-col="Best for">%s</td></tr>' % (
                         p["name"], w, short(p, "paid_from"), p["verdict"]["best_for"]))
    parts.append("</tbody></table>")
    for p in products:
        parts.append("<h2>%s in detail</h2>" % p["name"])
        parts.append("<p>%s</p>" % p["facts"].get("signature", "not verified"))
        parts.append("<p>%s</p>" % unconfirmed_text(p["facts"].get("free_tier", ""), p.get("fetched_at")))
        parts.append(affiliate_block(p, cfg))
    parts.append("<p>%s</p>" % closer(products, seed))
    return "\n".join(parts)


def build_howto(topic, products, cfg, seed):
    parts = []
    parts.append("<p>%s</p>" % opener(products, seed))
    steps = [
        "Write the hook first. You have about 1.5 seconds before a thumb moves on, so the first line of your script decides everything else.",
        "Generate three or four short clips. Vertical audiences forgive a weak story; they do not forgive a slow opening.",
        "Keep each generation under the length the model is happiest at. Pushing a clip past its comfortable limit is where motion starts to melt.",
        "Bring the clips into an editor before you touch captions. Auto-captions are good enough to ship and bad enough to look shipped.",
        "Post it, then look at the retention graph. The drop-off point tells you which sentence to cut next time.",
    ]
    parts.append("<h2>Step by step</h2><ol>")
    for s in steps:
        parts.append("<li><p>%s</p></li>" % s)
    parts.append("</ol>")
    parts.append("<h2>Tools used</h2>")
    for p in products:
        parts.append("<p><b>%s</b> &mdash; %s</p>" % (p["name"], p["verdict"]["best_for"]))
        parts.append(affiliate_block(p, cfg))
    parts.append("<p>%s</p>" % closer(products, seed))
    return "\n".join(parts)


REVIEW_OPENERS = [
    "One tool, one question: is it worth money in 2026? The short version, with the receipts.",
    "Most reviews of this tool pad out with feature lists. This one sticks to three things: what is free, what it costs, what it is genuinely good at.",
    "If you are short on time: every number below was read off the vendor's own plan pages this month.",
]

REVIEW_OPENERS_RUN = [
    "One tool, one question: is it worth money in 2026? The short version, with the receipts.",
    "Most reviews of this tool pad out with feature lists. This one sticks to three things: what is free, what it costs, what it is genuinely good at.",
    "If you are short on time: the credit maths below came out of our own account, not off a marketing page.",
]

REVIEW_TRANSITIONS = [
    "That is the whole pitch, in plain terms.",
    "Everything else on the vendor's site is decoration around those numbers.",
]


def sourcing_note(products):
    u"""来源句必须与证据一致。

    以前 build_review 一律写"下面的数字都读自厂商自己的套餐页": 对 PixVerse 这种
    我们自己花过积分的产品, 那句话把实测数据说成了二手转述; 而它的套餐网格其实是
    客户端渲染、我们根本读不到 —— 一句硬编码同时犯了贬低实测与吹嘘来源两种错。"""
    ran = len(ran_products(products))
    shown = len(run_items(products))
    if ran and ran == len(products):
        if shown == 0:
            return ("Every number on this page came out of an account we opened ourselves, "
                    "or off the vendor&#39;s own pages - the page says which.")
        return ("The files below came out of our own account; the prices are read off the "
                "vendor&#39;s own pages, and this page says which is which.")
    if ran:
        return ("%d of the tools here we ran ourselves; the rest is read off vendor pages." % ran)
    return "Numbers below were read off the vendor&#39;s own plan pages."


def review_opener(products, seed):
    u"""单品页开场句同样按证据分池: 没跑过才可以说"数字都来自套餐页"。"""
    pool = REVIEW_OPENERS_RUN if ran_products(products) else REVIEW_OPENERS
    return pick(pool, seed + 1)


def build_review(topic, products, cfg, seed):
    p = products[0]
    parts = []
    parts.append("<p>%s</p>" % review_opener(products, seed))
    parts.append("<p>Single-tool review: what %s gives you before you pay, what it costs once you do, "
                 "and the one job it is genuinely good at. %s</p>" % (p["name"], sourcing_note(products)))
    rows = []
    for key, label in axes_for(products):
        rows.append('<tr><th scope=row>%s</th><td data-col="%s">%s</td></tr>' % (label, label, short(p, key)))
    legend = ""
    if any('class="na"' in r for r in rows):
        legend = " <b>" + NA_TEXT + "</b> means that question does not exist for this kind of tool."
    parts.append("<h2>At a glance</h2><table>"
                 '<caption>Short answers only. ' + ("Read off our own account and the vendor&#39;s own pages. "
                 if run_items(products) else "Read off the vendor&#39;s own plan pages. ") + '<b>'
                 + DASH + '</b> means we have no confirmed number for it: we did not run that check, '
                 'or the page does not state it. We do not invent one.' + legend + '</caption><tbody>')
    parts.extend(rows)
    parts.append("</tbody></table>")
    for line in (p.get("price_notes") or []):
        parts.append("<p>%s</p>" % unconfirmed_text(line, p.get("fetched_at")))

    for note in (p.get("time_notes") or []):
        try:
            until = dt.date.fromisoformat(str(note.get("until", "")))
        except ValueError:
            continue  # 截止日缺失或解析不出就不渲染：宁缺不谎
        if dt.date.today() <= until:
            parts.append("<p>%s</p>" % unconfirmed_text(str(note.get("text", "")), p.get("fetched_at")))
    parts.append("<h2>Who it is for</h2>")
    parts.append('<p class="lead"><b>%s</b> %s.</p>' %
                 (pick(VERDICT_LEADS, seed + 20 + sum(ord(ch) for ch in p["id"]) % 7),
                  lc(p["verdict"]["best_for"])))
    parts.append('<p class="weak"><b>%s</b> %s</p>' %
                 (pick(WEAK_LEADS, seed + 31 + sum(ord(ch) for ch in p["id"]) % 5),
                  lc(p["verdict"]["weak_at"]).rstrip(".")))
    parts.append("<p>%s</p>" % pick(REVIEW_TRANSITIONS, seed + 2))
    parts.append("<p>Prices move, especially around promotional windows - this page marks its own review date, "
                 "so re-check the vendor's plan page before committing to a year.</p>")
    parts.append(affiliate_block(p, cfg))
    parts.append("<p>%s</p>" % closer(products, seed))
    return "\n".join(parts)



BUILDERS = {"comparison": build_comparison, "best": build_best, "howto": build_howto, "review": build_review}


def aff_configured(p, cfg):
    """这个产品的联盟链接配好了没。

    两种配法都算：affiliate_url（整条链接，各平台参数名不同，推荐这种），
    或 config.yaml 的 affiliate_tags 里的 tag（只适用于确认用 ?ref= 传参的厂商）。
    """
    tags = cfg.get("affiliate_tags") or {}
    full = p.get("affiliate_url")
    usable = isinstance(full, str) and full.startswith("http")
    return usable or bool(tags.get(p["id"]))


def affiliate_outbound(p, cfg):
    u"""真实要跳出去的联盟链接（T-003）。

    两种配法都算：affiliate_url（整条链接，推荐），或 config.yaml 的
    affiliate_tags 里的 tag（只适用于确认用 ?ref= 传参的厂商）。
    返回 None 表示这个产品还没接联盟，文章页就直接出官网，不套跳转层。"""
    tags = cfg.get("affiliate_tags") or {}
    tag = tags.get(p["id"])
    full = p.get("affiliate_url")
    url = p.get("affiliate") or p.get("site")
    if not isinstance(url, str) or not url.startswith("http"):
        url = p["site"]
    if isinstance(full, str) and full.startswith("http"):
        return full
    if tag:
        sep = "&" if "?" in url else "?"
        return "%s%sref=%s" % (url, sep, tag)
    return None


def go_href(p):
    return "/go/%s/" % p["id"]


def build_go_page(p, outbound):
    u"""站内跳转页：/go/<product-id>/。

    存在的意义是给联盟链接一个可数的站内地址（Cloudflare 日志里 /go/murf
    的命中数 = 真实点击数）。三条硬要求：noindex（不占收录）、0 秒
    meta refresh（真跳转）、带 rel 的兜底 <a>（浏览器禁用跳转时人还能走，
    且 sponsored 信号仍然出得去）。披露语句留在这里也留一份在文章页。"""
    n = xml_esc(p["name"])
    u = xml_esc(outbound)
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n"
            "<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<title>Opening %s</title>\n"
            "<meta name=\"robots\" content=\"noindex, nofollow\">\n"
            "<meta http-equiv=\"refresh\" content=\"0; url=%s\">\n"
            "<link rel=\"stylesheet\" href=\"/assets/site.css\">\n"
            "</head>\n<body>\n<main class=\"wrap\">\n"
            "<h1>Opening %s</h1>\n"
            "<p>This link takes you to the vendor&#39;s own site. We route it through "
            "here so we can count which links people actually follow; the ranking is "
            "not for sale either way. Some outbound links earn us a commission - see "
            "the disclosure page.</p>\n"
            "<p><a href=\"%s\" rel=\"sponsored nofollow noopener\">Continue to %s</a> "
            "if the page does not move on its own.</p>\n"
            "<p><a href=\"/\">All reviews</a> &middot; <a href=\"/about\">About "
            "and disclosure</a></p>\n"
            "</main>\n</body>\n</html>\n") % (n, u, n, u, n)


def affiliate_block(p, cfg):
    outbound = affiliate_outbound(p, cfg)
    href = go_href(p) if outbound else p["site"]
    return ('<div class="act"><div><div class="an">%s</div>'
            '<div class="as">%s</div></div>'
            '<div class="ap">%s</div>'
            '<a class="go" href="%s" rel="sponsored nofollow noopener" target="_blank">Open %s</a></div>'
            % (p["name"], unconfirmed_text(p.get("affiliate_terms", ""), p.get("fetched_at")),
               short(p, "paid_from"), href, p["name"]))


# FAQ 也按品类组走。以前四条里三条是视频腔: 语音工具没有"水印"也不产出 clips,
# 看剧平台既不是 credit 也不是"商用这些片段", 而"cinematic"那套说法对听书 App
# 完全不成立。分组: video(生成/剪辑类) / voice(语音类) / drama(看剧类)。
FAQ_GROUPS = {
    "ai_video": "video", "ai_avatar_video": "video", "editor": "video",
    "ai_voice": "voice", "short_drama": "drama", "ai_app_builder": "builder",
}


def build_faq(topic, products, seed):
    u"""问答按品类组取, 日期从 fetched_at 算, 不写死。

    最后一问(作者是否拿钱)全站共用: 它讲的是我们的做法, 与被测品类无关。
    """
    first = products[0]["name"]
    pair = natjoin([p["name"] for p in products]) if len(products) > 1 else first
    checked = checked_span(products)[1]
    group = FAQ_GROUPS.get(products[0].get("category"), "video")

    if group == "voice":
        qa = [
            ("Is %s free to use?" % first,
             "%s has a free tier, but it is metered by characters or by voice minutes rather than by "
             "clips. Treat it as a trial: the question that decides your month is how much you can "
             "generate, not how good the first sample sounds." % first),
            ("Can I use the audio commercially?",
             "That depends on the plan, not on the voice. Some tiers include a commercial licence from "
             "the cheapest paid plan upward; others require attribution on the free tier. Where the "
             "check could not confirm it, the table above shows a dash instead of a guess."),
            ("Which one should a beginner start with?",
             "The one whose default voices you can accept without rewriting the script. More controls "
             "is not the same as easier - it is usually more to learn before the first usable file."),
        ]
    elif group == "builder":
        qa = [
            ("Is %s free to use?" % first,
             "%s lists a free plan on its own pricing page with a small monthly credit allowance. Beyond "
             "that the credits run out and you buy more, so treat the free plan as a trial of one real "
             "project, not as a way to keep shipping." % first),
            ("Who owns what I build?",
             "That is the question the pricing page does not answer, and we are not going to guess at it. "
             "Where our check could not find ownership or licence terms, the table above shows a dash "
             "instead of a number."),
            ("Which one should a beginner start with?",
             "The one whose credit allowance covers the smallest real thing you want to ship. More controls "
             "is not the same as easier - it is more to learn before the first working screen."),
        ]
    elif group == "drama":
        qa = [
            ("Is %s free to watch?" % first,
             "The first episodes are free and the rest sit behind coins or a subscription. The real "
             "cost only becomes visible inside the app, which is why this page does not quote a coin "
             "price: we have not run them on a paid account, and we do not repeat numbers we could "
             "not read off a vendor page."),
            ("Can I re-use episodes in my own posts?",
             "%s publish no re-use licence terms on their own sites - the table above marks that row "
             "as unconfirmed instead of guessing one. If you plan to cut clips for promotion, get the "
             "answer in writing from the programme before you post, not from a blog about it." % pair),
            ("Which one should a beginner start with?",
             "Neither, if you are here to earn money. Start with whichever one tells you what a creator "
             "gets paid - on this pair neither does, so treat any percentage you read elsewhere as "
             "unconfirmed until the company itself says it."),
        ]
    else:
        qa = [
            ("Is %s free to use?" % first,
             "There is a free tier on %s, but it is metered: credits run out and the export usually "
             "carries a logo. Treat the free tier as a trial, not a plan." % first),
            ("Can I use these clips commercially?",
             "Not on a free account in most cases. Watermark and licence terms both bite. Check the "
             "current plan page before you sell anything made with it - these terms move."),
            ("Which one should a beginner start with?",
             "Whichever matches the look you keep failing to get. A tool that nails a style you do not "
             "want is still the wrong tool."),
        ]

    # 可选的两两问答: 直接接住 "X vs Y" 这种只提两家的问法, 也进 JSON-LD
    for q, a in (topic.get("pair_faq") or []):
        qa.append((q, a))
    qa.append(("Do the authors get paid for recommending one?",
               "Every spec on this page is taken from the vendor's own published pages, and the date at "
               "the top shows when that check last happened. We only describe hands-on use for a tool "
               "that has actually been run here. If affiliate tracking is switched on for a product, "
               "the button under that product is a tracked link; the ranking is not for sale either way."))
    return qa
def evidence(products, cfg, today):
    u"""页面证据类型与事实年龄。

    铁律: 只有 data/products.yaml 给某产品写了 hands_on 字段, 页面才允许说实测。
    没写就说 "built from vendor documentation" - 宁可朴素, 不虚称真人用过。
    stale_days 取本页最旧的 fetched_at, 供模板判断是否已过 facts_stale_days 窗口。
    """
    limit = int(cfg.get("facts_stale_days") or 90)
    ages = []
    for p in products:
        raw = str(p.get("fetched_at") or "").strip()
        if not raw:
            ages.append(9999)
            continue
        try:
            ages.append(max(0, (today - dt.date.fromisoformat(raw)).days))
        except ValueError:
            ages.append(9999)
    n = len(ran_products(products))
    if products and n == len(products):
        label = "hands-on verified"
    elif n:
        # 只说"仅依据官方页"会和同页的真实导出条自相矛盾; 只说"实测"又夸大了没跑的那些
        label = "%d of %d run by us, the rest from vendor pages" % (n, len(products))
    else:
        label = "built from vendor documentation"
    return label, (max(ages) if ages else None), limit


def jsonld_article(title, desc, url, published):
    d = {"@context": "https://schema.org", "@type": "Article", "headline": title,
         "description": desc, "datePublished": published, "dateModified": published,
         "author": {"@type": "Organization", "name": "Tool Versus Tool"}, "url": url}
    return d


# -*- coding: utf-8 -*-
def jsonld_media(p, base_url):
    u"""把真实导出文件挂成 VideoObject/AudioObject——12-07 实测文件变流量资产（D-212④）。
    纪律：uploadDate=真实生成日(hands_on)，不是构建日——首页 stamp 同坑(D-201/D-215)。
    字段有出处才出现：没文件不挂对象（Murf 的"免费不给导出"叙事正好靠不挂来说）；
    thumbnail 用已抽的真实帧；时长从 spec 解析，解析不出就不写 duration，宁缺不猜。"""
    r = p.get("run") or {}
    clip = r.get("clip")
    if not clip:
        return None
    d = {"@context": "https://schema.org",
         "@type": "AudioObject" if p.get("category") == "ai_voice" else "VideoObject",
         "name": "%s output from our run" % p["name"],
         "description": "%s Measured: %s" % (r.get("heard", ""), r.get("spec", "")),
         "contentUrl": base_url + str(clip)}
    if r.get("poster"):
        d["thumbnailUrl"] = base_url + str(r["poster"])
    if p.get("hands_on"):
        # GSC 12-09 站内信报两条：「uploadDate 的日期时间值无效」「缺少时区信息」——
        # 因为这里原样输出的是纯日期 2026-12-01。统一降为「该日历日 + 真实时区」：
        # 00:00:00+08:00 是日期粒度值在 ISO 8601 里的常规写法，不声称钟点。
        # 12-07 批次虽有原始文件钟点证据（Colossyan 13:38:53 / Synthesia 13:54:35 /
        # CapCut 14:08:25 / ElevenLabs 12:47:18），但 12-01 批次只剩复制时间，半数有钟点
        # 半数没有会形成两套口径，故一律到日粒度；要精修到秒请见 D-235 留的证据表。
        ho = str(p["hands_on"]).strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}$", ho):
            d["uploadDate"] = ho + "T00:00:00+08:00"
        elif re.match(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}$", ho):
            d["uploadDate"] = ho.replace(" ", "T") + ":00+08:00"
        elif re.match(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}$", ho):
            d["uploadDate"] = ho.replace(" ", "T") + "+08:00"
        else:
            d["uploadDate"] = ho  # 已带时区或其他格式，原样放行，不二次加工
    m = re.search(r"(\d+(?:\.\d+)?)\s?s\b", str(r.get("spec", "")))
    if m:
        d["duration"] = "PT%sS" % m.group(1)
    return d


def jsonld_faq(qa):
    return {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qa]}


def word_count(html):
    import re
    return len(re.sub(r"<[^>]+>", " ", html).split())



MONTHS = ("January", "February", "March", "April", "May", "June",
          "July", "August", "September", "October", "November", "December")
MON3 = tuple(m[:3] for m in MONTHS)
DAYS3 = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def fmt_date(d, short=False):
    u"""2026-12-01 -> '1 December 2026'; short=True -> '1 Dec 2026'。
       手写月名和星期: %B/%a 会随系统语言变(中文系统吐'12月'), %-d 在 Windows 上直接报错,
       而 RSS 的 pubDate 按 RFC 必须是英文缩写。"""
    if not isinstance(d, dt.date):
        try:
            d = dt.date.fromisoformat(str(d))
        except Exception:
            return "date not recorded"
    names = MON3 if short else MONTHS
    return "%d %s %d" % (d.day, names[d.month - 1], d.year)


def rfc_date(d):
    return "%s, %02d %s %d 00:00:00 +0000" % (DAYS3[d.weekday()], d.day, MON3[d.month - 1], d.year)


def checked_span(products):
    u"""本页核验日 = 各产品 fetched_at 里最旧的那个(保守口径, 和 stale 判定同一把尺子)。"""
    ds = []
    for p in products:
        try:
            ds.append(dt.date.fromisoformat(str(p.get("fetched_at") or "").strip()))
        except ValueError:
            continue
    if not ds:
        return "date not recorded", "no date"
    d = min(ds)
    return fmt_date(d), fmt_date(d, short=True)



# 没真跑过全部产品的页面, 不许用上面那批"文件/渲染"口吻的开场与收尾。
# 理由同 D-153: OPENERS 里第 2、4 条("file explorer 里才住着真相" /
# "每一行都出自我们自己做的文件")对没跑过的产品就是虚假实测声明(红线 2)。
# 今天实测只是没抽中, 而抽取按 slug 哈希确定, 以后新增页面完全可能抽中 —— 所以分池堵洞。
OPENERS_TERMS = [
    "Every company in this category publishes a pricing page. Far fewer publish what you are allowed to do with what you make, and that is the line worth reading twice.",
    "The ads all reach for the same three words: effortless, unlimited, professional. What decides your month is the small print none of those ads is quoting.",
    "Screenshots flatter everyone. What a vendor writes down about its own limits is the less flattering and considerably more useful document.",
    "Before you compare a single output, compare the answers each company is willing to put in writing. That gap is usually the whole product.",
]

CLOSERS_TERMS = [
    "One answer, if you want it: buy the one that tells you what you may publish, and treat the other as a negotiation you will have to win by email.",
    "Do not commit to a year. Take one month, hit the meter on purpose, and see what the company says when you ask it a direct question.",
    "They are all good at something. The tiebreaker is which answer you can get in writing before you pay.",
    "Ask each one the same two questions before a dollar moves: what am I allowed to publish, and what happens when the free meter runs out. Not every vendor will answer both.",
]


def opener(products, seed):
    u"""开场句按证据选池: 只有整页产品都真跑过, 才可以说"我们自己做的文件"。"""
    # 两个条件都要: 跑过(否则是假实测), 且确实是出画面的视频工具(否则"渲染队列"
    # "第二条片子"这种说法对语音与数字人平台根本不成立)。12-07 就栽在只看前者。
    pool = (OPENERS if len(ran_products(products)) == len(products)
            and all(p.get("category") == "ai_video" for p in products)
            else OPENERS_TERMS)
    return pick(pool, seed + 1)


def closer(products, seed):
    pool = (CLOSERS if len(ran_products(products)) == len(products)
            and all(p.get("category") == "ai_video" for p in products)
            else CLOSERS_TERMS)
    return pick(pool, seed + 3)


DASH = "&#8212;"          # 表格里"没有可确认数据"的呈现
NA_TEXT = "Not applicable"   # 与破折号不同: 这类工具根本没有这个概念
UNCONFIRMED_RE = re.compile(r"not verified|needs_signup|\bunconfirmed\b", re.I)


# 注意：这里只做"换词"，绝不做"删句"。
# 曾经写法是删掉 not verified 再补日期，那会把 Synthesia 的
# "...report around 25% via Rewardful - not verified on official pages"
# 变成 "...report around 25% via Rewardful on official pages" —— 意思正好反过来，属于造假。
UNCONFIRMED_SWAP = (
    (re.compile(r"\bnot verified\b", re.I), "unconfirmed"),
    (re.compile(r"\bneeds_signup\b", re.I), "not yet confirmed in a partner dashboard"),
)


def unconfirmed_text(v, fetched=""):
    u"""渲染层兜底：任何用户可见文本都不许出现占位词（合规闸门 G 段）。
       只换词不改语义，也不动数据文件 —— 自动端辖区的 affiliate_terms 由这里兜住，
       网页端辖区的 facts 则已在 data/products.yaml 里改成带日期的正式说法（T-004②）。"""
    if not isinstance(v, str) or not UNCONFIRMED_RE.search(v):
        return v
    out = v
    for pat, sub in UNCONFIRMED_SWAP:
        out = pat.sub(sub, out)
    return out


def cell_value(v):
    u"""表格单元格：未核实一律渲染成破折号，含义由表注说明（T-004①）。

    但只有整格都没有信息才画破折号。像 Free tier exists, limits not verified
    这种半已知半未知的，把整格涂成 — 会连带抹掉「确实有免费档」这条真事实，
    那是另一种不准确。所以先剥掉占位词看还剩不剩下信息，剩下就保留句子只换词。"""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    t = str(v or "").strip()
    if not t or t.lower() in ("none", "see below"):
        return DASH
    # "n/a" 不是"我们没查到", 是"这类工具没有这个概念"。以前两者都画破折号,
    # 等于对用户假装问题存在、只是我们没答案 —— 那是另一种不诚实。
    if t.lower() in ("n/a", "na", "not applicable"):
        return '<span class="na">%s</span>' % NA_TEXT
    if UNCONFIRMED_RE.search(t):
        rest = re.sub(r"[-,]?\s*\(?\b(?:not verified|unconfirmed|needs_signup)\b\s*\)?", "", t, flags=re.I)
        rest = re.sub(r"\bas of \d{1,2} \w{3} \d{4}", "", rest, flags=re.I)
        rest = re.sub(r"\s+", " ", rest).strip(" -,.()")
        return DASH if not rest else unconfirmed_text(t)
    return t

def short(p, key):
    u"""表格只准用短结论(facts_short); 长段实测记录留在正文, 不许倒进单元格。
       未核实的值一律渲染成破折号(T-004①), 含义由表注说明, 不拿占位词糊用户。"""
    fs = p.get("facts_short") or {}
    v = fs[key] if key in fs else (p.get("facts") or {}).get(key, "")
    out = cell_value(v)
    if out != DASH and not fs and len(str(v)) > 46:
        return "see below"
    return out


def run_items(products):
    u"""只有 data 里写了 run 的产品才允许出现在证据区。没跑过的不配画面。"""
    out = []
    for p in products:
        r = p.get("run")
        if not r or not r.get("poster"):
            continue
        out.append({
            "name": p["name"], "id": p["id"],
            "poster": r["poster"], "clip": r.get("clip", ""),
            "spec": [x.strip() for x in str(r.get("spec", "")).split("/")],
            "cost": r.get("cost", ""),
            # 说明行只放方位; 完整标识(如 "MINIMAX | Hailuo AI")留在凭证读数里
            "wm": (str(r.get("watermark", "")).split(",")[-1].strip() if r.get("watermark") else ""),
            "heard": r.get("heard", ""), "receipts": r.get("receipts", []),
            # alt 默认按"我们自己的导出成品"写；但有些图不是成品(例如 Murf 那张是
            # 拒绝导出的弹窗)。成品之外的图必须在 run 里自带 alt, 否则模板会替它
            # 撒一个更漂亮的谎。
            "slab_name": r.get("slab_name", ""),
            "alt": (r.get("alt") or "Frame from our own %s export: %s. Measured %s."
                    % (p["name"], r.get("heard", "not described"), r.get("spec", ""))),
            "prompt": r.get("prompt", ""),
            # 账本条由这两个实测整数算出来, 模板里不许手写百分比
            "credits_start": r.get("credits_start"),
            "credits_cost": r.get("credits_cost"),
        })
    return out


def evidence_state(products):
    u"""首页行标签。"跑没跑"只许用 ran_products（唯一判据）——12-07 的教训就是
    这个判据被接到 run_items(要求画面)上，把两家都跑过的语音页标成 "1 of 2 run"。
    "Real clips" 则要求每家都有真 clip 才许说，画面/文件的事不混进跑没跑。"""
    n, tot = len(ran_products(products)), len(products)
    if tot and all((p.get("run") or {}).get("clip") for p in products):
        return "Real clips", True
    if tot and n == tot:
        return "All run by us", True
    if n:
        return "%d of %d run" % (n, tot), True
    return "Vendor pages only", False
def meter_rows(runs):
    u"""把"免费额度到底能跑几条"算成可画的数据。只有 run 里写了实测整数才算,
       缺任何一个就整行不出现 —— 宁可不画, 不猜。"""
    out = []
    for r in runs:
        st, co = r.get("credits_start"), r.get("credits_cost")
        if not st or not co:
            continue
        clips = st // co
        left = st - clips * co
        out.append({"name": r["name"], "clips": clips, "left": left,
                    "pct": round(clips * co * 100.0 / st, 1), "start": st, "cost": co})
    return out



def build_slabs(items):
    u"""文章页的大字量块。三个数全部由 data 里的实测整数算出来:
       跑不了几条 / 同一句话出几种结果 / 免费导出有几条是干净的。
       数据不齐就整块不出现, 不拿估计值凑。"""
    runs = run_items(items)
    if not runs:
        return ""
    m = meter_rows(runs)
    parts = []
    if m:
        lo = min(x["clips"] for x in m)
        at_lo = [x["name"] for x in m if x["clips"] == lo]
        above = [x for x in m if x["clips"] > lo]
        line = "<b>clip%s before you pay anything.</b> %s %s there" % (
            "s" if lo != 1 else "", natjoin(at_lo), "stops" if len(at_lo) == 1 else "stop")
        if above:
            line += ", while %s gets %s" % (
                natjoin([x["name"] for x in above]),
                " and ".join(str(x["clips"]) for x in above) if len(above) > 1
                else "%d" % above[0]["clips"])
        line += ". We counted by spending the credits."
        parts.append('<div class="slab"><div class="big">%d</div><div class="lab">%s</div></div>' % (lo, line))
    heard = [r for r in runs if r["heard"]]
    if len(heard) > 1:
        # "Not three versions" 的 three 以前写死, 两家的页面也会说"不是三个版本"。
        # 数量词一律跟着实际家数走(与 pull_statement 同一口径)。
        w = {2: "two", 3: "three", 4: "four", 5: "five"}.get(len(heard), str(len(heard)))
        parts.append('<div class="slab"><div class="big">%d</div><div class="lab">'
                     'different films from one sentence. Not %s versions of the same shot &#8212; '
                     'different shots.</div></div>' % (len(heard), w))
    # 只有真的会生成画面的产品才配进"干净导出"这一格。
    # CapCut 这类剪辑器不产帧, 把它算成"一条干净导出"数字没错但说法误导。
    gen = [p for p in items if p.get("category") == "ai_video"]
    other = [p for p in items if p.get("category") != "ai_video"]
    # 以前要求 len(gen) > 1, 于是单品页(含 PixVerse 定价页)整块消失。
    # 但"免费导出干不干净"对一家工具同样是可实测的事实, 没有理由不说。
    if gen:
        clean = sum(1 for p in gen if p["facts"].get("watermark_on_free") is False)
        n = len(gen)
        if n == 1:
            tail = ("The generator here stamps a logo." if clean == 0 else
                    "The generator here ships without one.")
        else:
            tail = ("All %d of the generators stamp a logo." % n if clean == 0 else
                    "%d of %d generators ship without one." % (clean, n))
        if other:
            tail += " %s here %s an editor, so there is no frame to stamp." % (
                natjoin([p["name"] for p in other]), "is" if len(other) == 1 else "are")
        parts.append('<div class="slab%s"><div class="big">%d</div><div class="lab">'
                     '<b>clean frame%s on the free export.</b> %s Read off the exported frames.</div></div>' % (
                         (" hot" if clean == 0 else ""), clean, "" if clean == 1 else "s", tail))
    if not parts:
        return ""
    return '<div class="slabs">%s</div>' % "".join(parts)



def _sha(b, path=None):
    u"""内容哈希。文本资源先归一行尾再算。

    同一份文件在 Windows 工作副本里是 CRLF、在 CI 的 Linux 检出里是 LF,
    直接哈希会让两台机器算出两个 ?v=: 本地跑一次全站 HTML 翻一遍, CI 跑一次又翻回来。
    自动端 D-160 记的"本地重跑只有日期+哈希噪声"就是这个根因。噪声一大,
    真改了 CSS 也埋在里面看不出来, 缓存键形同虚设。

    只对文本扩展名归一: 字体/图片/视频是二进制, 里面偶然出现的 0D0A 不是换行,
    一并 replace 会改坏字节、哈希反而更飘(2026-12-04 我自己踩过一次)。"""
    if path is not None and str(path).lower().endswith(TEXT_EXT):
        b = b.replace(b"\r\n", b"\n")
    return hashlib.sha256(b).hexdigest()[:12]


TEXT_EXT = (".css", ".js", ".svg", ".html", ".txt", ".xml", ".json", ".map")
def version_assets(site_dir):
    u"""给 /assets 与 /media 下每个文件算内容哈希, 再把 HTML/CSS 里指向它们的 URL 加上 ?v=。

    为什么必须做: Cloudflare Pages 默认给静态资源 4 小时强缓存。改了 CSS 但 URL 不变时,
    浏览器会拿旧 CSS 配新 HTML —— 新版式规则缺失, 大字块退回 18px 且左边缘和分区标题
    错开 380px, 用户看到的就是"内容左对齐很奇怪"。这是部署缺陷, 不是设计问题。
    哈希进 URL 后, 内容一变 URL 就变, 旧条目自然失效, 用户不用手动清缓存。
    """
    # 先给 CSS 内部的字体/背景 URL 加版本(字体改了 CSS 里也要跟着变)
    css_p = site_dir / "assets" / "site.css"
    if css_p.exists():
        css = css_p.read_text(encoding="utf-8")
        def sub_url(m):
            rel = m.group(1)
            f = site_dir / rel.lstrip("/")
            return "url('%s?v=%s')" % (rel, _sha(f.read_bytes(), f)) if f.exists() else m.group(0)
        css = re.sub(r"url\('(/assets/[^']+?)'\)", sub_url, css)
        css_p.write_text(css, encoding="utf-8")

    ver = {}
    for sub in ("assets", "media"):
        d = site_dir / sub
        if not d.exists():
            continue
        for f in sorted(d.rglob("*")):
            if f.is_file():
                ver["/" + f.relative_to(site_dir).as_posix()] = _sha(f.read_bytes(), f)
    return ver


def apply_versions(html, ver):
    u"""把 HTML 里指向 /assets 与 /media 的 URL 换成带内容哈希的版本号。"""
    pat = re.compile(r'((?:src|href|poster)=")(/[^"]+?)(")')

    def rep(m):
        pre, rel, post = m.group(1), m.group(2), m.group(3)
        base = rel.split("?")[0]
        v = ver.get(base)
        # 三个捕获组必须原样拼回: 上一版漏了收尾引号, 生成出
        # href="/assets/favicon.svg?v=xxx type=" 这种把属性引号吃掉的 HTML
        tail = ("?v=" + v) if v else ""
        return pre + base + tail + post

    return pat.sub(rep, html)



def hero_topic(topics, prods, hero):
    u"""首屏按钮指向哪一篇: 优先指向与 hero 组恰好同家的对比页(首屏说 N-way,
       链接页必须真是那 N 家); 没有恰好页时取覆盖 hero 组的页; 再没有就退回
       "真跑过的产品最多、并列按 priority"。
       12-07 泛化时抓到的旧账: 旧规则只看谁最多, 把 3-way 文案指向了 4 家的
       去水印页——文案与链接目标各说各话。"""
    hids = {c["id"] for c in hero}
    ordered = sorted(topics, key=lambda x: x.get("priority", 99))
    def tids(t):
        return {i for i in t.get("products", []) if i in prods}
    if hids:
        exact = [t for t in ordered if tids(t) == hids]
        if exact:
            return exact[0]
        cover = [t for t in ordered if hids <= tids(t)]
        if cover:
            return cover[0]
    best, score = None, 0
    for t in ordered:
        n = len(run_items([prods[i] for i in t.get("products", []) if i in prods]))
        if n > score:
            best, score = t, n
    return best if best else (topics[0] if topics else None)
def _clip_seconds(c):
    u"""从 run.spec 解析时长("5.04 s"→5.04)。解析不出返回 None。"""
    for x in c.get("spec") or []:
        m = re.match(r"^(\d+(?:\.\d+)?)\s?s$", str(x).strip())
        if m:
            return float(m.group(1))
    return None


def hero_products(prods):
    u"""首屏只收"跑过、有画面、且用的是同一条 prompt"的 ai_video 产品——取最大同-prompt
    组(并列取先出现的), 不足两家不配当首屏(没有对比可言)。第四个 ai_video 工具若用
    不同 prompt 跑, 它进不了首屏: "ONE PROMPT, TYPED IDENTICALLY" 和
    "typed identically into every tool" 必须对首屏每一家都成立。
    时长不许做分组键: 现有三家是 5.04/5.17/5.04——差 0.13 秒是导出抖动, 不是不同实验;
    滑杆量程另由 hero_duration 取整下界, 保证擦洗区间对所有 clip 都有效。"""
    shown = run_items([p for p in prods.values() if p.get("category") == "ai_video"])
    groups = {}
    for c in shown:
        key = str(c.get("prompt") or "")
        if key:
            groups.setdefault(key, []).append(c)
    best = max(groups.values(), key=len) if groups else []
    return best if len(best) >= 2 else []


def hero_duration(hero):
    u"""滑杆量程 = 所有 hero clip 时长的最小值取整(今天 5.04/5.17/5.04 -> 5)。
    解析不出时退回 5 并说明: 那是现行站点的既有量程, 不是新造事实。"""
    ds = [_clip_seconds(c) for c in hero]
    if ds and all(d is not None for d in ds):
        return int(min(ds))
    return 5


def hero_slabs(hero):
    u"""首屏三块数字牌, 数字全由 hero 数据算, 模板不手写:
    牌1 = 单价多数派与各家收费(缺实测整数就不画, 与 meter_rows 同纪律);
    牌2 = 家数; 牌3 = 干净帧数(水印判据, 0 时句式是"全部盖章")。
    注意: 牌2 后半句的点名观察("PixVerse dropped the crowd...")是编辑内容,
    hero 换人时它不会自动跟——那是文案决定, 闸门拦不住, 已记台账。"""
    if not hero:
        return ""
    n = len(hero)
    word = WORD.get(n, str(n)).lower()
    by_cost = {}
    for c in hero:
        co = c.get("credits_cost")
        if co is None:
            return ""
        by_cost.setdefault(co, []).append(c)
    maj = max(by_cost, key=lambda k: len(by_cost[k]))
    mg = by_cost[maj]

    def joined(lst):
        ns = [x.get("slab_name") or x["name"] for x in lst]
        if len(ns) == 1:
            return ns[0]
        if len(ns) == 2:
            return " and ".join(ns)
        return ", ".join(ns[:-1]) + " and " + ns[-1]

    if len(mg) == 1:
        sent = "%s charges it" % joined(mg)
    elif len(mg) == 2:
        sent = "%s both charge it" % joined(mg)
    else:
        sent = "%s all charge it" % joined(mg)
    for co in sorted(k for k in by_cost if k != maj):
        g = by_cost[co]
        sent += "; %s %s %d" % (joined(g), "charges" if len(g) == 1 else "charge", co)

    durs = [_clip_seconds(c) for c in mg]
    secs = int(min(durs)) if durs and all(d is not None for d in durs) else None
    res = None
    for x in mg[0].get("spec") or []:
        m = re.match(r"^\d+x(\d+)$", str(x).strip())
        if m:
            res = "%sP" % m.group(1)
            break
    if secs and res:
        lead = "<b>credits for one %s clip</b> at %s. %s." % (
            WORD.get(secs, str(secs)).lower() + "-second", res, sent)
    elif secs:
        lead = "<b>credits for one %s clip</b>. %s." % (
            WORD.get(secs, str(secs)).lower() + "-second", sent)
    elif res:
        lead = "<b>credits for one clip</b> at %s. %s." % (res, sent)
    else:
        lead = "<b>credits</b>. %s." % sent

    clean = sum(1 for c in hero if not str(c.get("wm") or "").strip())
    if clean == 0:
        lab3 = "<b>clean frames.</b> All %s stamp a logo on the free export " \
               "&mdash; read off the exported pixels." % word
    else:
        lab3 = "<b>clean frames.</b> %d of %s came out without a logo " \
               "&mdash; read off the exported pixels." % (clean, word)

    return ('<div class="slabs">\n'
            '  <div class="slab"><div class="big">%s</div><div class="lab">%s</div></div>\n'
            '  <div class="slab"><div class="big">%d</div><div class="lab">'
            'different films from one sentence. PixVerse dropped the crowd; '
            'Kling took &ldquo;drone&rdquo; literally.</div></div>\n'
            '  <div class="slab hot"><div class="big">%d</div><div class="lab">%s</div></div>\n'
            '</div>') % (maj, lead, n, clean, lab3)


def build_diagram(hero):
    u"""方法图示: 一条 prompt 进, N 个工具并行, N 种结果出。
       文字全部来自 run 字段, 生成器不编造; 少于 2 个不画。
       分支几何由家数算出来(12-07 泛化: 以前写死三条线三个点)。"""
    if len(hero) < 2:
        return ""
    n = len(hero)
    lanes = []
    for c in hero:
        st, co = c.get("credits_start"), c.get("credits_cost")
        pct = round(co * 100.0 / st, 1) if st and co else 0
        lanes.append(
            '<div class="dlane"><div class="dhead"><b>%s</b><i>%s</i></div>'
            '<div class="dbar"><u style="width:%s%%"></u></div>'
            '<div class="dout"><b>%s</b></div></div>'
            % (c["name"], c["spec"][0] if c["spec"] else "", pct, c["heard"]))
    m = meter_rows(hero)
    legend = []
    if m:
        legend.append("<span>bar = credits burned by one clip %s</span>"
                      % " / ".join("<b>%d/%d</b>" % (x["cost"], x["start"]) for x in m))
        legend.append("<span>clips before you pay %s</span>"
                      % " / ".join("<b>%d</b>" % x["clips"] for x in m))
    wm_yes = sum(1 for c in hero if str(c.get("wm", "")).strip())
    legend.append("<span>clean frames <em>%d</em></span>"
                  % max(0, len(hero) - wm_yes))
    legend.append("<span>one generation each, no re-rolls</span>")
    step = 48.0 / (n - 1)
    ys = [8 + step * k for k in range(n)]
    fan = "".join(
        ('<path d="M150 32 L 400 32" stroke="#DDE1E6" stroke-width="1" fill="none"/>'
         if abs(y - 32) < 0.01 else
         '<path d="M150 32 C 200 32, 200 %s, 400 %s" stroke="#DDE1E6" stroke-width="1" '
         'fill="none"/>' % ("%g" % y, "%g" % y))
        for y in ys)
    dots = "".join('<circle cx="330" cy="%s" r="2.5" fill="#A32E1E"/>' % ("%g" % y) for y in ys)
    return ('<div class="diagram"><div class="dbox">'
            '<div class="din"><div class="dinput"><b>ONE PROMPT, TYPED IDENTICALLY</b>'
            '<span>%s</span></div>'
            '<div class="dfan"><svg viewBox="0 0 400 64" preserveAspectRatio="none" aria-hidden="true">'
            '<path d="M0 32 H150" stroke="#14161A" stroke-width="1" fill="none"/>'
            '%s<circle cx="150" cy="32" r="3" fill="#14161A"/>'
            '%s</svg></div></div>'
            '<div class="dlanes" style="--n:%d">%s</div>'
            '<div class="dlegend">%s</div></div></div>') % (
        hero[0]["prompt"], fan, dots, n, "".join(lanes), " ".join(legend))
def audio_rows(products):
    u"""语音类的文件凭证，塞进凭证带同一个 .recs 网格里。

    为什么不塞出处条：出处条的语义是"画面"，而 run_items 要求 poster 才算有画面 ——
    为放音频去放宽那个门槛，会连带打穿 slabs / diagram / stage 三处对画面的假设
    （12-07 已经因为判据混用踩过一次，别再犯）。所以音频回到它该在的地方：凭证。

    去重规则（12-07 渲染图抓到的 bug：Murf 出现两列）：有画面的产品由 run_items
    出列，它"没有文件可播"的空态写进自己的 receipts（数据里，不是模板里——模板
    全站共用，把"拦住我们的那个弹窗"焊死在模板里，等于替没有弹窗的产品造证据）。
    本函数只接没画面的语音产品：有 clip 给播放器+receipts，没 clip 只给 receipts。

    三个决定按自动端 12-07 拍的：preload="none" 点了才载；Murf 给"没有文件"的空态
    对照（两家免费墙位置相反，这条不并排放就看不出来）；播放器先用浏览器原生控件，
    不做皮肤（自定义控件属版式，要另出渲染图）。audio_html 走 |safe 注入，
    模板的 autoescape 帮不到它，数据值在这里自己转义。"""
    out = []
    for p in products:
        if p.get("category") != "ai_voice":
            continue
        r = p.get("run") or {}
        if r.get("poster"):
            continue
        lis = "".join("<li>%s</li>" % hesc(str(x)) for x in r.get("receipts", []))
        if not lis:
            continue
        if r.get("clip"):
            out.append('<div class="rec"><b>%s</b><p><audio preload="none" controls src="%s"></audio></p>'
                       '<ul><li>What you can play here is the file we downloaded, not a sample the vendor '
                       'supplied: %s</li>%s</ul></div>'
                       % (hesc(p["name"]), r["clip"], hesc(str(r.get("spec", ""))), lis))
        else:
            out.append('<div class="rec"><b>%s</b><ul>%s</ul></div>' % (hesc(p["name"]), lis))
    return "".join(out)
def evidence_headline(runs, products):
    u"""出处条那行标题: 输入是否同源、生成了几次、保住了几个文件, 三件事分开说。

    12-07 之后同页可能出现: 逐字贴稿(Colossyan)、加指令的同一段稿(Syren 那句
    "do not rewrite")、我方旧素材再剪辑(CapCut) —— 说成"一条 prompt"就是假话。
    更要命的是文件数: murf-vs-elevenlabs 是 2 次生成、只有 ElevenLabs 那 1 个文件
    能带走(Murf 被免费墙的 Export 弹窗拦下)。以前按"有画面的条数"写 N exports,
    既少说了真文件, 又把没导出的说成导出了。

    判据全部来自数据: 全同 / 最短那条是其余的子串(同稿不同指令) / 真不同。"""
    gens = [p for p in products if p.get("run")]
    files = [p for p in gens if (p.get("run") or {}).get("clip")]
    ps = [str((p.get("run") or {}).get("prompt") or "") for p in gens]
    uniq = list(dict.fromkeys([x for x in ps if x]))
    if len(uniq) <= 1:
        head = "one prompt"
    else:
        core = min(uniq, key=len)
        if core and all(core in x for x in uniq):
            head = "the same script, given differently"
        else:
            head = "%d different inputs" % len(uniq)
    g, fc = len(gens), len(files)
    if fc == g:
        mid = "%d export%s" % (g, "" if g == 1 else "s")
    else:
        mid = "%d file%s kept out of %d generation%s" % (
            fc, "" if fc == 1 else "s", g, "" if g == 1 else "s")
    return "Evidence &mdash; %s, %s, no re-rolls" % (head, mid)


def prompt_block(runs):
    u"""只有一条 prompt 时才给复制按钮; 输入不同就逐条列明, 不假装共用。
    复制按钮是 getElementById("copy") 单例, 放多个会互相抢, 所以多输入时不放。"""
    uniq = list(dict.fromkeys([str(r.get("prompt") or "") for r in runs]))
    uniq = [u for u in uniq if u]
    if len(uniq) <= 1:
        p = uniq[0] if uniq else ""
        return ('<p class="pp"><b>Prompt</b> &mdash; <span class="q">%s</span>'
                '<button class="btn ghost" id="copy" type="button" data-copy="%s">Copy it</button></p>'
                % (p, p))
    return "".join('<p class="pp"><b>Prompt &middot; %s</b> &mdash; <span class="q">%s</span></p>'
                   % (r["name"], r["prompt"]) for r in runs if str(r.get("prompt") or ""))


def build_stage(hero):
    u"""文章页的钉住叙事: 三格画面钉住, 三段文字滚过去,
       滚动进度同步推三条片子的 currentTime。少于 2 条不成立。"""
    if len(hero) < 2:
        return ""
    blocks = []
    for c in hero:
        blocks.append('<p><span class="who">%s</span>%s<em>.</em></p>' % (c["name"], c["heard"]))
    cells = "".join(
        '<div class="mcell"><img class="mstill" src="%s" alt="%s">'
        '<video class="mclip" muted playsinline preload="none" tabindex="-1" aria-hidden="true" '
        'poster="%s" src="%s"></video>'
        '<div class="mcap">%s<i>%s</i></div></div>'
        % (c["poster"], c["alt"], c["poster"], c["clip"], c["name"],
           " / ".join(c["spec"][:2])) for c in hero)
    return ('<div class="stage" id="stage">'
            '<div class="moment"><div class="mrow">%s</div>'
            '<div class="mtrack"><b class="mhead"></b><em class="mpct">0%%</em></div></div>'
            '<div class="stage-copy">%s</div></div>') % (cells, "".join(blocks))


def site_fingerprint():
    u"""site/ 下每个文件的 路径 -> 字节数:内容哈希。
       用来判断这次生成到底动没动产物（T-004③，断掉重渲染刷日志的老毛病）。"""
    if not SITE.exists():
        return {}
    out = {}
    for f in SITE.rglob("*"):
        if f.is_file():
            b = f.read_bytes()
            # 仓库里 *.html 是 eol=lf, 但 Windows 上写出来是 CRLF。归一后再算,
            # 否则每次本地重生成都会把行尾翻转当成"产物变了", 日志跟着说谎
            # (2026-12-04 实测: 报"产物变动 9 个文件", 而 git numstat 显示内容零差异)。
            if f.suffix.lower() in TEXT_EXT:
                b = b.replace(b"\r\n", b"\n")
            out[f.relative_to(SITE).as_posix()] = "%d:%s" % (len(b), hashlib.sha256(b).hexdigest()[:12])
    return out


def diff_fingerprints(before, after):
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    changed = sorted(k for k in set(before) & set(after) if before[k] != after[k])
    return added, changed, removed


def main():
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    before = site_fingerprint()
    cfg = load_cfg()
    # 域名邮箱: 留空则 about.html 不展示联系方式(合规检查会告警提醒)
    contact_email = (cfg.get("contact_email") or "").strip()
    prods = {p["id"]: p for p in load("products.yaml").get("products", [])}
    topics = load("topics.yaml").get("topics", [])
    topics = sorted(topics, key=lambda t: t.get("priority", 99))
    if limit:
        topics = topics[:limit]

    env = Environment(loader=FileSystemLoader(str(TPL), encoding="utf-8"),
                      autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)
    art = env.get_template("article.html")
    idx = env.get_template("index.html")

    SITE.mkdir(exist_ok=True)
    (SITE / "assets").mkdir(exist_ok=True)
    for f in ("site.css", "site.js", "favicon.svg"):
        shutil.copyfile(TPL / f, SITE / "assets" / f)
    for d in ("fonts", "bg", "vendor"):
        (SITE / "assets" / d).mkdir(exist_ok=True)
        for f in (TPL / d).glob("*"):
            shutil.copyfile(f, SITE / "assets" / d / f.name)
    today = dt.date.today()

    # 站点级"最近核验日" = 全台账最旧的 fetched_at, 与文章页同一把尺子(checked_span)。
    # 以前首页那枚 "We ran this <date>" 传的是 fmt_date(today): 素材实际 2026-12-01 跑的,
    # 章上的日期却每天跟着日历走 —— 等于每天新增一次并没有发生的核验。
    # 2026-12-06 由自动端抓到, 修法就是这一行(用户指令: 别两端各跑生成器, 跟两页一起带上)。
    ck_site_full, ck_site_short = checked_span([p for p in prods.values() if p.get("fetched_at")])

    # 但首页那枚 "We ran this" 讲的是"画面哪天跑的", 只能取有 run 数据那批的最旧日期,
    # 不能拿全台账最旧(ReelShort 的 11-29 是条款核验日, 不是跑画面的日子)。
    # 首页的 masthead 日期与那枚章说的是同一件事(画面哪天跑的), 所以用同一个口径;
    # 混用两个日期会让读者以为其中一个是过期的。站点级最旧日期留给 about/404 用。
    ck_run_full, ck_run_short = checked_span([p for p in prods.values() if p.get("run")])
    # about 页从内联字符串挪进模板: 之前正是那串拼接漏了 viewport, 手机端被截断
    ab = env.get_template("about.html")
    _ver = version_assets(SITE)
    _about = ab.render(site_name=cfg["site_name"], tagline=cfg["site_tagline"], base_url=cfg["site_domain"].rstrip("/"),
                  contact=contact_email, checked=ck_site_full, checked_short=ck_site_short,
                  stale_limit=int(cfg.get("facts_stale_days") or 90),
                  counts={"posts": len(topics), "run": len(ran_products(list(prods.values())))})
    (SITE / "about.html").write_text(apply_versions(_about, _ver), encoding="utf-8", newline="\n")

    # 404 页归生成器所有（T-005）。之前它是手放进去的静态文件，
    # 一旦哪天重生成被人当垃圾清了，Pages 就会退回 SPA 兜底，全站又变 soft 404
    # （D-146：顶层有 404.html 才会关掉那个兜底）。长相按设计合同，
    # 只用已有类，不新增 CSS；走 apply_versions 才能拿到 ?v= 哈希（D-93）。
    nf = env.get_template("404.html")
    _notfound = nf.render(site_name=cfg["site_name"],
                          base_url=cfg["site_domain"].rstrip("/"),
                          checked=ck_site_full, checked_short=ck_site_short,
                          counts={"posts": len(topics),
                                  "run": len(ran_products(list(prods.values())))})
    (SITE / "404.html").write_text(apply_versions(_notfound, _ver), encoding="utf-8", newline="\n")

    made, entries = [], []
    for t in topics:
        slug = t["slug"]
        seed = sum(ord(ch) for ch in slug)
        items = [prods[i] for i in t["products"] if i in prods]
        if not items:
            continue
        builder = BUILDERS.get(t["type"], build_comparison)
        body = builder(t, items, cfg, seed)
        faq = build_faq(t, items, seed)

        url = "%s/%s/" % (cfg["site_domain"].rstrip("/"), slug)
        # 订阅摘要与 JSON-LD 描述: 用排产表的 blurb(首页台账那行用的也是它)。
        # 以前这里直接拿标题再拼一个点, 结果九条 RSS 摘要全是标题复读,
        # 还产出 "Which App Actually Pays?." 这种问号后面跟句号的重复标点。
        base = str(t.get("blurb") or t["title"]).strip()
        desc = base[:150].rstrip()
        if not desc.endswith((".", "?", "!")):
            desc += "."
        ld = [jsonld_article(t["title"], desc, url, today.isoformat()), jsonld_faq(faq)]
        ld += [x for x in (jsonld_media(prods[mid], cfg["site_domain"].rstrip("/"))
                         for mid in t.get("structured_media") or [] if mid in prods) if x]
        jsonld = "\n".join(
            "<script type=\"application/ld+json\">%s</script>"
            % json.dumps(x, ensure_ascii=False) for x in ld)

        ev_label, ev_stale, ev_limit = evidence(items, cfg, today)
        runs = run_items(items)
        ck_full, ck_short = checked_span(items)
        prompt = runs[0]["prompt"] if runs else ""
        heard = [{"name": p["name"], "heard": (p.get("run") or {}).get("heard", "")}
                 for p in items if (p.get("run") or {}).get("heard")]
        slabs = build_slabs(items)
        stage = build_stage(runs)
        html = art.render(title=t["title"], meta_desc=desc, canonical=url, base_url=cfg["site_domain"].rstrip("/"),
                         site_name=cfg["site_name"], updated=fmt_date(today),
                         read_min=max(1, round(word_count(body) / 210)), tldr=body_tldr(t, items),
                         body=body, faq=faq, jsonld=jsonld,
                         affiliate_live=any(aff_configured(x, cfg) for x in items),
                         run=runs, prompt=prompt, heard=heard, slabs=slabs,
                         headline=evidence_headline(runs, items) if runs else "",
                         audio_html=audio_rows(items),
                         prompt_html=prompt_block(runs) if runs else "",
                         stage=stage,
                         counts={"posts": len(topics), "run": len(ran_products(list(prods.values())))},
                         checked=ck_full, checked_short=ck_short,
                         evidence_label=ev_label, stale_days=ev_stale, stale_limit=ev_limit)
        d = SITE / slug
        d.mkdir(exist_ok=True)
        (d / "index.html").write_text(apply_versions(html, _ver), encoding="utf-8", newline="\n")
        made.append((slug, word_count(html)))
        entries.append({"title": t["title"], "url": "/%s/" % slug, "date": today.isoformat(),
                        "desc": desc})

    # 撤出排产的旧页面必须从 site/ 清掉，否则它变成一个没有入口、
    # 但 URL 仍然 200 的孤儿页：sitemap/rss/首页都不提它，可它还挂在站上，
    # 而且内容停留在撤单前的旧措辞（2026-12-03 实测：合规闸门 G 段 7 处
    # 未核实占位词全部来自这一个孤儿页）。
    # Cloudflare Pages 的 _redirects 只支持 301/302/303/307/308，给不了 410，
    # 所以这里直接删目录 —— URL 回 404，对主动撤下的页面语义是对的。
    # 护栏：只有排产表非空时才清理，防止 topics.yaml 读坏了把整站删掉。
    kept = {slug for slug, _ in made}
    if kept:
        for d in sorted(SITE.iterdir()):
            if not d.is_dir() or d.name in kept:
                continue
            if not (d / "index.html").exists():
                continue
            if (d.name.startswith((".", "_"))):
                continue
            shutil.rmtree(d)
            print("   [下线] 撤出排产的页面已删除: %s/" % d.name)

    # T-003：给接了联盟的产品生成站内跳转页 /go/<id>/。
    # 只给"真的配了联盟链接 + 确实出现在某个页面上"的产品做，
    # 没配联盟的产品文章页直出官网，不套这一层。
    # 上面那段孤儿清理不会误删这里：它只删"自己带 index.html 的顶层目录"，
    # site/go/ 本身没有 index.html，所以走 continue 被跳过。
    used_ids = set()
    for t in topics:
        for pid in t.get("products") or []:
            used_ids.add(pid)
    go_made = []
    for pid in sorted(used_ids):
        p = prods.get(pid)
        if not p:
            continue
        outbound = affiliate_outbound(p, cfg)
        if not outbound:
            continue
        gd = SITE / "go" / pid
        gd.mkdir(parents=True, exist_ok=True)
        (gd / "index.html").write_text(apply_versions(build_go_page(p, outbound), _ver),
                                       encoding="utf-8", newline="\n")
        go_made.append(pid)
    if go_made:
        print("   [跳转层] /go/ 已生成: %s" % ", ".join(go_made))

    out = cfg["site_domain"].rstrip("/")
    # 首页证据带顺序 = products.yaml 的书写顺序, 不临时编一个排名出来
    # 首屏那三格的前提是"同一条 prompt、并排比成品"(合同 3 节与 5 节): 图示写死
    # ONE PROMPT TYPED IDENTICALLY、SVG 只画三条泳道、积分条按 credits/条 互比、
    # 滑块 MD=min(5, 最短片长)。12-07 补进语音与数字人素材后 run_items 变成 6 条,
    # 里面有两个不同输入和一个再剪辑产物 —— 前提不再成立, aria-label 会写成
    # "6 real clips made from one prompt" 这种假话。所以首屏只收同一 prompt 的视频组;
    # 新证据在文章页的出处条与凭证里, 一处没少。
    hero = hero_products(prods)
    ht = hero_topic(topics, prods, hero)
    hero_slug = ht["slug"] if ht else ""
    way_n = len(run_items([prods[i] for i in ht["products"] if i in prods])) if ht else len(hero)
    hero_cta = ("Read the %d-way test" % way_n) if hero else "Browse all checks"
    closing_cta = ("Open the %d-way comparison" % way_n) if hero else "Browse all checks"
    rows = []
    for t in topics:
        its = [prods[i] for i in t["products"] if i in prods]
        if not its:
            continue
        # seed 必须在这里重算: 循环外的 seed 是上一段文章循环留下的残值,
        # 用它挑图会让所有行挑到同一张
        rseed = sum(ord(ch) for ch in t["slug"])
        state, live = evidence_state(its)
        rr = run_items(its)
        try:
            dmin = min(dt.date.fromisoformat(str(p["fetched_at"])) for p in its if p.get("fetched_at"))
        except ValueError:
            dmin = today
        rows.append({"slug": t["slug"], "title": t["title"],
                     "desc": t.get("blurb") or t["title"],
                     "tools": [p["name"] for p in its], "state": state, "state_live": live,
                     # 同一页里跑过的工具都不止一个: 按 slug 确定性挑一张,
                     # 既避免整列缩略图全是同一帧, 也不会有"挑了没跑过的那个"的风险
                     "peek": (pick(rr, rseed)["poster"] if rr else ""),
                     "peek_alt": (pick(rr, rseed)["alt"] if rr else ""),
                     "date": fmt_date(dmin, short=True)})
    idx_html = idx.render(site_name=cfg["site_name"], tagline=cfg["site_tagline"], base_url=out,
                          posts=sorted(topics, key=lambda x: x.get("priority")), prods=prods,
                          today=today.isoformat(), hero=hero, rows=rows,
                          hero_prompt=hero[0]["prompt"] if hero else "",
                          hero_dur=hero_duration(hero),
                          hero_word=WORD.get(len(hero), str(len(hero))),
                          way_word=WORD.get(way_n, str(way_n)),
                          slabs_html=hero_slabs(hero),
                          meter=meter_rows(hero),
                          hero_slug=hero_slug, hero_cta=hero_cta,
                          closing_cta=closing_cta,
                          diagram=build_diagram(hero),
                          checked=ck_run_full, checked_short=ck_run_short,
                          counts={"posts": len(topics), "run": len(ran_products(list(prods.values())))})
    (SITE / "index.html").write_text(apply_versions(idx_html, _ver), encoding="utf-8", newline="\n")

    # Cloudflare Pages 读站根的 _headers。带版本号的资源可以放心 immutable;
    # HTML 必须每次回源, 否则版式改动要等缓存过期才生效。
    (SITE / "_headers").write_text(
        "/assets/*\n  Cache-Control: public, max-age=31536000, immutable\n"
        "/media/*\n  Cache-Control: public, max-age=31536000, immutable\n\n"
        "/*.html\n  Cache-Control: public, max-age=0, must-revalidate\n"
        "/\n  Cache-Control: public, max-age=0, must-revalidate\n"
        "/*/\n  Cache-Control: public, max-age=0, must-revalidate\n\n"
        "/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n",
        encoding="utf-8")

    # /go/ 不进索引：页面自己带 noindex，这里再挡一道爬虫抓取
    (SITE / "robots.txt").write_text(
        "User-agent: *\nAllow: /\nDisallow: /go/\nSitemap: %s/sitemap.xml\n" % out,
        encoding="utf-8")
    _ik = cfg.get("indexnow_key") or ""
    if _ik:
        (SITE / (_ik + ".txt")).write_text(_ik, encoding="utf-8")
    sm = ["<?xml version=\"1.0\" encoding=\"UTF-8\"?>",
          "<urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">",
          "<url><loc>%s/</loc><lastmod>%s</lastmod></url>" % (out, today.isoformat())]
    sm += ["<url><loc>%s/%s/</loc><lastmod>%s</lastmod></url>" % (out, s, today.isoformat()) for s, _ in made]
    sm.append("<url><loc>%s/about</loc><lastmod>%s</lastmod></url>"
              % (out, today.isoformat()))  # 单文件页规范形态=不带斜杠（D-253）
    sm.append("</urlset>")
    (SITE / "sitemap.xml").write_text("\n".join(sm), encoding="utf-8")

    rss = ["<?xml version=\"1.0\" encoding=\"UTF-8\"?>",
           "<rss version=\"2.0\"><channel><title>%s</title><link>%s/</link><description>%s</description>"
           % (cfg["site_name"], out, cfg["site_tagline"])]
    for e in entries:
        rss.append("<item><title>%s</title><link>%s%s</link><guid>%s%s</guid><pubDate>%s</pubDate>"
                   "<description>%s</description></item>"
                   % (xml_esc(e["title"]), out, e["url"], out, e["url"],
                      rfc_date(today), xml_esc(e["desc"])))
    rss.append("</channel></rss>")
    (SITE / "rss.xml").write_text("\n".join(rss), encoding="utf-8")

    tags = cfg.get("affiliate_tags") or {}
    live = sum(1 for p in prods.values() if aff_configured(p, cfg))
    LOGS.mkdir(exist_ok=True)
    # T-004③：产物字节真变了才写日志。以前每次跑都追加一行，
    # 哪怕生成器输出与上一轮逐字节相同 —— 定时任务一多，日志就成了噪音流水账。
    added, changed, removed = diff_fingerprints(before, site_fingerprint())
    touched = added + changed + removed
    line = "%s 生成 %d 篇, 累计 %d 词, 联盟链接已配置 %d/%d 个产品" % (
        dt.datetime.now().isoformat(timespec="seconds"), len(made), sum(w for _, w in made), live, len(prods))
    if touched:
        line += " | 产物变动 %d 个文件" % len(touched)
        with open(LOGS / "生成日志.txt", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    else:
        line += " | 产物无变化, 本次不写日志"
    print(line)
    if touched:
        for n in touched[:8]:
            print("      改:", n)
        if len(touched) > 8:
            print("      ...另 %d 个" % (len(touched) - 8))
    for s, w in made:
        print("   %-42s %5d words" % (s + "/", w))
    if live == 0:
        print("\n[!] 联盟链接一个都没配置 -> 这个站点目前不产生任何收益。")
        print("    批准后在 data/products.yaml 该产品下加 affiliate_url: <整条追踪链接>。")
        print("    affiliate_tags 只给确认用 ?ref= 传参的厂商：Impact 用 ?im_ref=/?io=，")
        print("    PartnerStack 用 ?via=/?fprl=，拼错等于页面上没有可追踪链接。")


def body_tldr(t, items):
    if len(items) == 1:
        return "%s is the one to reach for when you need %s. Its free tier is a trial, not a plan." % (
            items[0]["name"], items[0]["verdict"]["best_for"])
    # 注意: tldr 经 autoescape, 写 &mdash; 会原样显示成字面文本, 所以用真破折号字符
    #
    # 这句以前对全站一律写 "pay for X ... none of them will hand you a clean frame":
    # 对看剧平台不是"付钱买它"的意思, "干净的画面"更是只有生成工具才有的东西。
    # 现在动词按品类、收尾按证据: 没全部真跑过就不提"画面", 只提表里那两个真问题。
    view_only = all(p.get("category") == "short_drama" for p in items)
    verb = "the pick is" if view_only else "pay for"
    if len(run_items(items)) == len(items):
        tail = ("Everything else in this page is supporting detail \u2014 and none of them "
                "will hand you a clean frame until you do.")
    else:
        tail = ("Everything else is supporting detail \u2014 and the two answers that decide it "
                "are in the table below: what you may publish, and what it costs when the free "
                "meter runs out.")
    return "If you want %s, %s %s. If you want %s, %s %s. %s" % (
        lc(items[0]["verdict"]["best_for"]), verb, items[0]["name"],
        lc(items[1]["verdict"]["best_for"]), verb, items[1]["name"], tail)

def xml_esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


if __name__ == "__main__":
    main()
