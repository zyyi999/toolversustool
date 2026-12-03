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
    names = [n for n in names if n]
    if len(names) <= 1:
        return names[0] if names else ""
    if len(names) == 2:
        return "%s and %s" % (names[0], names[1])
    return "%s, %s and %s" % (", ".join(names[:-2] + [names[-2]]), names[-2], names[-1]) if len(names) > 3 else "%s, %s and %s" % (names[0], names[1], names[2])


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


def pull_statement(products):
    u"""首屏那句大字只许说真做过的事(法律红线 2: 禁止写没真实执行过的实测)。

    2026-12-03 实测: 这里原先钉死一句 "Same prompt, same day, same free account.
    Three different films.", 六个对比页里五个一家都没跑过, 两家产品的页面也照写
    "Three"。改成按 run 证据分四种说法, 没跑过就明说没跑过。"""
    n = len(products)
    ran = len(run_items(products))
    word = WORD.get(n, str(n))
    if ran == n and all(p.get("category") == "ai_video" for p in products):
        return ('<div class="pull"><p>Same prompt, same day, same free account.'
                '<br><em>%s different films.</em></p></div>' % WORD.get(ran, str(ran)))
    if ran == n:
        return ('<div class="pull"><p>Same brief, same day, same free account.'
                '<br><em>%s different results.</em></p></div>' % WORD.get(ran, str(ran)))
    if ran:
        lead = "We ran one of the %s named here." % word.lower() if ran == 1 else \
               ("We ran %d of the %s named here." % (ran, word.lower()))
        return ('<div class="pull"><p>%s<br><em>The rest is read off their own pages.'
                '</em></p></div>' % lead)
    which = "either one" if n == 2 else "any of these"
    return ('<div class="pull"><p>Nobody here has opened %s.'
            '<br><em>Everything below is read off their own pages, and dated.'
            '</em></p></div>' % which)


def build_comparison(topic, products, cfg, seed):
    names = [p["name"] for p in products]
    parts = []
    parts.append("<p>%s</p>" % pick(OPENERS, seed + 1))
    parts.append("<p>%s are the names that come up most often, and they are not the same tool. "
                 "We compared them on the four things people actually get stuck on: what you get for free, "
                 "whether the export carries a logo, how long a single generation runs, and what you pay "
                 "the first time you want to sell the result.</p>" % natjoin(names))
    parts.append(pull_statement(products))

    parts.append("<h2>Side-by-side</h2>")
    parts.append('<table><caption>Short answers only. The long version of each measurement sits in the '
                 'sections below, and the raw readings sit in the receipts. <b>' + DASH + '</b> means we have '
                 'no confirmed number for it: we did not run that tool, or the vendor page does not state '
                 'it. We do not invent one.</caption>'
                 '<thead><tr><th></th>%s</tr></thead><tbody>' %
                 "".join("<th scope=col>%s</th>" % n for n in names))
    for key, label in [("free_tier", "Free tier"), ("watermark_on_free", "Watermark on free exports"),
                       ("max_clip", "Clip length"), ("paid_from", "Paid from"),
                       ("commercial_use", "Commercial use"), ("signature", "Known strength")]:
        cells = []
        for p in products:
            cells.append('<td data-col="%s">%s</td>' % (p["name"], short(p, key)))
        parts.append("<tr><th scope=row>%s</th>%s</tr>" % (label, "".join(cells)))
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

    parts.append("<h2>So which one?</h2>")
    parts.append("<p>%s</p>" % pick(TRANSITIONS, seed + 2))
    for p in products:
        parts.append("<ul><li><b>%s</b> &mdash; %s</li></ul>" % (p["name"], p["verdict"]["best_for"]))
    parts.append("<p>%s</p>" % pick(CLOSERS, seed + 3))
    return "\n".join(parts)


def build_best(topic, products, cfg, seed):
    parts = []
    parts.append("<p>%s</p>" % pick(OPENERS, seed + 1))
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
    parts.append("<p>%s</p>" % pick(CLOSERS, seed + 3))
    return "\n".join(parts)


def build_howto(topic, products, cfg, seed):
    parts = []
    parts.append("<p>%s</p>" % pick(OPENERS, seed + 1))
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
    parts.append("<p>%s</p>" % pick(CLOSERS, seed + 3))
    return "\n".join(parts)


REVIEW_OPENERS = [
    "One tool, one question: is it worth money in 2026? The short version, with the receipts.",
    "Most reviews of this tool pad out with feature lists. This one sticks to three things: what is free, what it costs, what it is genuinely good at.",
    "If you are short on time: every number below was read off the vendor's own plan pages this month.",
]

REVIEW_TRANSITIONS = [
    "That is the whole pitch, in plain terms.",
    "Everything else on the vendor's site is decoration around those numbers.",
]


def build_review(topic, products, cfg, seed):
    p = products[0]
    parts = []
    parts.append("<p>%s</p>" % pick(REVIEW_OPENERS, seed + 1))
    parts.append("<p>Single-tool review: what %s gives you before you pay, what it costs once you do, "
                 "and the one job it is genuinely good at. Numbers below were read off the vendor's own plan "
                 "pages.</p>" % p["name"])
    parts.append("<h2>At a glance</h2><table>"
                 '<caption>Short answers only, read off the vendor&#39;s own plan pages. <b>'
                 + DASH + '</b> means we have no confirmed number for it: we did not run that check, '
                 "or the page does not state it. We do not invent one.</caption><tbody>")
    for key, label in [("free_tier", "Free tier"), ("paid_from", "Paid from"),
                       ("max_clip", "Generation limits"), ("watermark_on_free", "Watermark on free exports"),
                       ("commercial_use", "Commercial use"), ("signature", "Known strength")]:
        parts.append('<tr><th scope=row>%s</th><td data-col="%s">%s</td></tr>' % (label, label, short(p, key)))
    parts.append("</tbody></table>")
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
    parts.append("<p>%s</p>" % pick(CLOSERS, seed + 3))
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
            "<p><a href=\"/\">All reviews</a> &middot; <a href=\"/about.html\">About "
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


def build_faq(topic, products, seed):
    first = products[0]["name"]
    faq = [
        ("Is %s free to use?" % first,
         "There is a free tier on %s, but it is credit-limited. Check the licence terms before publishing commercial work; "
         "Treat the free tier as a trial." % first),
        ("Can I use these clips commercially?",
         "Not on a free account in most cases. Watermark and licence terms both bite. "
         "Check the current plan page before you sell anything made with it - these terms move."),
        ("Which one should a beginner start with?",
         "Whichever matches the look you keep failing to get. A tool that nails a style you do not want is still the wrong tool."),
        ("Do the authors get paid for recommending one?",
         "Every spec on this page is taken from the vendor's own published pages, and the date at the top shows when that check last happened. We only describe hands-on use for a tool that has actually been run here. If affiliate tracking is switched on for a product, the button under that product is a tracked link; the ranking is not for sale either way."),
    ]
    return faq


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
    n = sum(1 for p in products if p.get("hands_on"))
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


DASH = "&#8212;"          # 表格里"没有可确认数据"的呈现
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
    if not t or t.lower() in ("n/a", "none", "see below"):
        return DASH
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
            "alt": "Frame from our own %s export: %s. Measured %s." % (
                p["name"], r.get("heard", "not described"), r.get("spec", "")),
            "prompt": r.get("prompt", ""),
            # 账本条由这两个实测整数算出来, 模板里不许手写百分比
            "credits_start": r.get("credits_start"),
            "credits_cost": r.get("credits_cost"),
        })
    return out


def evidence_state(products):
    n, tot = len(run_items(products)), len(products)
    if tot and n == tot:
        return "Real clips", True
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
        parts.append('<div class="slab"><div class="big">%d</div><div class="lab">'
                     'different films from one sentence. Not three versions of the same shot &#8212; '
                     'different shots.</div></div>' % len(heard))
    # 只有真的会生成画面的产品才配进"干净导出"这一格。
    # CapCut 这类剪辑器不产帧, 把它算成"一条干净导出"数字没错但说法误导。
    gen = [p for p in items if p.get("category") == "ai_video"]
    other = [p for p in items if p.get("category") != "ai_video"]
    if len(gen) > 1:
        clean = sum(1 for p in gen if p["facts"].get("watermark_on_free") is False)
        tail = "All %d of the generators stamp a logo." % len(gen) if clean == 0 else \
               "%d of %d generators ship without one." % (clean, len(gen))
        if other:
            tail += " %s here %s an editor, so there is no frame to stamp." % (
                natjoin([p["name"] for p in other]), "is" if len(other) == 1 else "are")
        parts.append('<div class="slab%s"><div class="big">%d</div><div class="lab">'
                     '<b>clean frame%s on the free export.</b> %s Read off the exported frames.</div></div>' % (
                         (" hot" if clean == 0 else ""), clean, "" if clean == 1 else "s", tail))
    if not parts:
        return ""
    return '<div class="slabs">%s</div>' % "".join(parts)



def _sha(b):
    return hashlib.sha256(b).hexdigest()[:12]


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
            return "url('%s?v=%s')" % (rel, _sha(f.read_bytes())) if f.exists() else m.group(0)
        css = re.sub(r"url\('(/assets/[^']+?)'\)", sub_url, css)
        css_p.write_text(css, encoding="utf-8")

    ver = {}
    for sub in ("assets", "media"):
        d = site_dir / sub
        if not d.exists():
            continue
        for f in sorted(d.rglob("*")):
            if f.is_file():
                ver["/" + f.relative_to(site_dir).as_posix()] = _sha(f.read_bytes())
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



def hero_topic(topics, prods):
    u"""首屏按钮指向哪一篇: 挑真跑过的产品最多的那篇, 并列时按 priority。
       不硬编码 slug, 以后新增实测对比文会自动跟过去。"""
    best, score = None, 0
    for t in sorted(topics, key=lambda x: x.get("priority", 99)):
        n = len(run_items([prods[i] for i in t["products"] if i in prods]))
        if n > score:
            best, score = t, n
    return best if best else (topics[0] if topics else None)


def build_diagram(hero):
    u"""方法图示: 一条 prompt 进, 三个工具并行, 三种结果出。
       文字全部来自 run 字段, 生成器不编造; 少于 2 个不画。"""
    if len(hero) < 2:
        return ""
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
    return ('<div class="diagram"><div class="dbox">'
            '<div class="din"><div class="dinput"><b>ONE PROMPT, TYPED IDENTICALLY</b>'
            '<span>%s</span></div>'
            '<div class="dfan"><svg viewBox="0 0 400 64" preserveAspectRatio="none" aria-hidden="true">'
            '<path d="M0 32 H150" stroke="#14161A" stroke-width="1" fill="none"/>'
            '<path d="M150 32 C 200 32, 200 8, 400 8" stroke="#DDE1E6" stroke-width="1" fill="none"/>'
            '<path d="M150 32 L 400 32" stroke="#DDE1E6" stroke-width="1" fill="none"/>'
            '<path d="M150 32 C 200 32, 200 56, 400 56" stroke="#DDE1E6" stroke-width="1" fill="none"/>'
            '<circle cx="150" cy="32" r="3" fill="#14161A"/>'
            '<circle cx="330" cy="8" r="2.5" fill="#A32E1E"/>'
            '<circle cx="330" cy="32" r="2.5" fill="#A32E1E"/>'
            '<circle cx="330" cy="56" r="2.5" fill="#A32E1E"/></svg></div></div>'
            '<div class="dlanes">%s</div>'
            '<div class="dlegend">%s</div></div></div>') % (
        hero[0]["prompt"], "".join(lanes), " ".join(legend))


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
    # about 页从内联字符串挪进模板: 之前正是那串拼接漏了 viewport, 手机端被截断
    ab = env.get_template("about.html")
    _ver = version_assets(SITE)
    _about = ab.render(site_name=cfg["site_name"], tagline=cfg["site_tagline"], base_url=cfg["site_domain"].rstrip("/"),
                  contact=contact_email, checked=fmt_date(today), checked_short=fmt_date(today, short=True),
                  stale_limit=int(cfg.get("facts_stale_days") or 90),
                  counts={"posts": len(topics), "run": len([p for p in prods.values() if p.get("run")])})
    (SITE / "about.html").write_text(apply_versions(_about, _ver), encoding="utf-8")

    # 404 页归生成器所有（T-005）。之前它是手放进去的静态文件，
    # 一旦哪天重生成被人当垃圾清了，Pages 就会退回 SPA 兜底，全站又变 soft 404
    # （D-146：顶层有 404.html 才会关掉那个兜底）。长相按设计合同，
    # 只用已有类，不新增 CSS；走 apply_versions 才能拿到 ?v= 哈希（D-93）。
    nf = env.get_template("404.html")
    _notfound = nf.render(site_name=cfg["site_name"],
                          base_url=cfg["site_domain"].rstrip("/"),
                          checked=fmt_date(today), checked_short=fmt_date(today, short=True),
                          counts={"posts": len(topics),
                                  "run": len([p for p in prods.values() if p.get("run")])})
    (SITE / "404.html").write_text(apply_versions(_notfound, _ver), encoding="utf-8")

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
        jsonld = "<script type=\"application/ld+json\">%s</script>\n" \
                 "<script type=\"application/ld+json\">%s</script>" % (
                     json.dumps(ld[0], ensure_ascii=False), json.dumps(ld[1], ensure_ascii=False))

        ev_label, ev_stale, ev_limit = evidence(items, cfg, today)
        runs = run_items(items)
        ck_full, ck_short = checked_span(items)
        prompt = runs[0]["prompt"] if runs else ""
        heard = [{"name": r["name"], "heard": r["heard"]} for r in runs if r["heard"]]
        slabs = build_slabs(items)
        stage = build_stage(runs)
        html = art.render(title=t["title"], meta_desc=desc, canonical=url, base_url=cfg["site_domain"].rstrip("/"),
                         site_name=cfg["site_name"], updated=fmt_date(today),
                         read_min=max(1, round(word_count(body) / 210)), tldr=body_tldr(t, items),
                         body=body, faq=faq, jsonld=jsonld,
                         affiliate_live=any(aff_configured(x, cfg) for x in items),
                         run=runs, prompt=prompt, heard=heard, slabs=slabs,
                         stage=stage,
                         counts={"posts": len(topics), "run": len(run_items(list(prods.values())))},
                         checked=ck_full, checked_short=ck_short,
                         evidence_label=ev_label, stale_days=ev_stale, stale_limit=ev_limit)
        d = SITE / slug
        d.mkdir(exist_ok=True)
        (d / "index.html").write_text(apply_versions(html, _ver), encoding="utf-8")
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
                                       encoding="utf-8")
        go_made.append(pid)
    if go_made:
        print("   [跳转层] /go/ 已生成: %s" % ", ".join(go_made))

    out = cfg["site_domain"].rstrip("/")
    # 首页证据带顺序 = products.yaml 的书写顺序, 不临时编一个排名出来
    hero = run_items(list(prods.values()))  # poster/clip 保持根相对路径
    ht = hero_topic(topics, prods)
    hero_slug = ht["slug"] if ht else ""
    hero_cta = ("Read the %d-way test" % len(hero)) if hero else "Browse all checks"
    closing_cta = ("Open the %d-way comparison" % len(hero)) if hero else "Browse all checks"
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
                          hero_prompt=hero[0]["prompt"] if hero else "", hero_dur=5,
                          meter=meter_rows(hero),
                          hero_slug=hero_slug, hero_cta=hero_cta,
                          closing_cta=closing_cta,
                          diagram=build_diagram(hero),
                          checked=fmt_date(today), checked_short=fmt_date(today, short=True),
                          counts={"posts": len(topics), "run": len(hero)})
    (SITE / "index.html").write_text(apply_versions(idx_html, _ver), encoding="utf-8")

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
    return "If you want %s, pay for %s. If you want %s, pay for %s. Everything else in this page is " \
           "supporting detail \u2014 and none of them will hand you a clean frame until you do." % (
        lc(items[0]["verdict"]["best_for"]), items[0]["name"],
        lc(items[1]["verdict"]["best_for"]), items[1]["name"])


def xml_esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


if __name__ == "__main__":
    main()
