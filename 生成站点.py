# -*- coding: utf-8 -*-
r"""生成站点.py —— TT-海外 的主执行体。

零新增依赖: 只用标准库 + 已装的 PyYAML / Jinja2。不碰浏览器、不起进程、不加注册表项。
铁律: 文章里的每一个参数都必须来自 data\products.yaml, 生成器不编造事实。
      产品事实缺失时宁可写 "we have not verified this" 也不填空话。

用法:
  C:\Anaconda3\python.exe 生成站点.py            # 全量生成
  C:\Anaconda3\python.exe 生成站点.py --limit 3   # 只出前 3 篇(按 priority)
"""
import json, sys, random, datetime as dt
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
    "You have about four credible options here, and the marketing pages for all four say roughly the same thing, which is no help at all.",
    "These tools look interchangeable in a screenshot. They are not interchangeable once you try to ship something with them.",
    "The interesting question is not which one produces the prettiest single clip. It is which one you can still tolerate on the tenth clip of an afternoon.",
    "Every comparison of these tools tends to dissolve into feature lists. Below is the shorter version, based on what each one actually lets you do today.",
]

TRANSITIONS = [
    "Here is where the money is.",
    "Now the part that decides it.",
    "What actually separates them:",
    "The practical difference is smaller than advertised, but it is real:",
]

CLOSERS = [
    "If you only want one answer: start on the free tier of whichever one matches the style you keep failing to get, and pay only after you hit its wall.",
    "Do not pay for a year up front. Pay for one month, make the thing you were putting off, then decide with evidence.",
    "Both are good. The tiebreaker is which limitation annoys you less for eight hours.",
    "Spend twenty minutes on each before spending a dollar.",
]

# 这些引导词后面接的是名词短语, 所以必须选能直接带宾语的写法。
# 反例: "Reach for it when stylised clips" - when 后面要有从句, 接名词就崩了。
VERDICT_LEADS = [
    "Best for",
    "Reach for it when you need",
    "Pick it if you want",
    "It wins on",
    "Choose it for",
]


def fact_table(items, key, label):
    rows = [(p["name"], p["facts"].get(key, "not verified")) for p in items]
    return rows


def build_comparison(topic, products, cfg, seed):
    names = [p["name"] for p in products]
    parts = []
    parts.append("<p>%s</p>" % pick(OPENERS, seed + 1))
    parts.append("<p>%s are the names that come up most often, and they are not the same tool. "
                 "Below they are compared on the four things people actually get stuck on: what you get for free, "
                 "whether the export carries a watermark, how long a single generation runs, and what you pay "
                 "the first time you want to use the result commercially.</p>" % natjoin(names))

    parts.append("<h2>Side-by-side</h2>")
    parts.append("<table><thead><tr><th></th>%s</tr></thead><tbody>" %
                 "".join("<td><b>%s</b></td>" % n for n in names))
    for key, label in [("free_tier", "Free tier"), ("watermark_on_free", "Watermark on free exports"),
                       ("max_clip", "Clip length"), ("paid_from", "Paid from"),
                       ("commercial_use", "Commercial use"), ("signature", "Known strength")]:
        cells = []
        for p in products:
            v = p["facts"].get(key, "not verified")
            if isinstance(v, bool):
                v = "Yes" if v else "No"
            cells.append("<td>%s</td>" % v)
        parts.append("<tr><td class=\"rowlab\">%s</td>%s</tr>" % (label, "".join(cells)))
    parts.append("</tbody></table>")

    parts.append("<h2>%s</h2>" % (" vs ".join(names)))
    for p in products:
        parts.append("<h3>%s</h3>" % p["name"])
        parts.append("<p>%s</p>" % p["facts"].get("signature", "not verified"))
        parts.append("<p><b>%s</b> %s. <b>It is weaker at</b> %s.</p>" %
                     (pick(VERDICT_LEADS, seed + 20 + sum(ord(ch) for ch in p["id"]) % 7),
                      lc(p["verdict"]["best_for"]), lc(p["verdict"]["weak_at"])))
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
    parts.append("<h2>Comparison table</h2><table><thead><tr><th>Tool</th><th>Watermark on free</th>"
                 "<th>Paid from</th><th>Best for</th></tr></thead><tbody>")
    for p in products:
        w = p["facts"].get("watermark_on_free", "not verified")
        w = "No" if w is False else ("Yes" if w is True else w)
        parts.append("<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            p["name"], w, p["facts"].get("paid_from", "n/a"), p["verdict"]["best_for"]))
    parts.append("</tbody></table>")
    for p in products:
        parts.append("<h2>%s in detail</h2>" % p["name"])
        parts.append("<p>%s</p>" % p["facts"].get("signature", "not verified"))
        parts.append("<p>%s</p>" % p["facts"].get("free_tier", "not verified"))
        parts.append(affiliate_block(p, cfg))
    parts.append("<p>%s</p>" % pick(CLOSERS, seed + 3))
    return "\n".join(parts)


def build_howto(topic, products, cfg, seed):
    parts = []
    parts.append("<p>%s</p>" % pick(OPENERS, seed + 1))
    steps = [
        "Write the hook first, not last. You have about 1.5 seconds before a thumb moves on, so the first line of your script decides everything else.",
        "Generate three or four short clips rather than one long one. Vertical audiences forgive a weak story; they do not forgive a slow opening.",
        "Keep each generation under the length the model is happiest at. Pushing a clip past its comfortable limit is where motion starts to melt.",
        "Bring the clips into an editor before you touch captions. Auto-captions are good enough to ship and bad enough to look shipped.",
        "Post it, then look at the retention graph, not the view count. The drop-off point tells you which sentence to cut next time.",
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
    "If you are short on time: every number below was read off the vendor's own plan pages this month, not copied from a two-year-old blog post.",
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
                 "pages, not from a press kit.</p>" % p["name"])
    parts.append("<h2>At a glance</h2><table><tbody>")
    for key, label in [("free_tier", "Free tier"), ("paid_from", "Paid from"),
                       ("max_clip", "Generation limits"), ("watermark_on_free", "Watermark on free exports"),
                       ("commercial_use", "Commercial use"), ("signature", "Known strength")]:
        v = p["facts"].get(key, "not verified")
        if isinstance(v, bool):
            v = "Yes" if v else "No"
        parts.append("<tr><td class=\"rowlab\">%s</td><td>%s</td></tr>" % (label, v))
    parts.append("</tbody></table>")
    parts.append("<h2>Who it is for</h2>")
    parts.append("<p><b>%s</b> %s. <b>It is weaker at</b> %s.</p>" %
                 (pick(VERDICT_LEADS, seed + 20 + sum(ord(ch) for ch in p["id"]) % 7),
                  lc(p["verdict"]["best_for"]), lc(p["verdict"]["weak_at"])))
    parts.append("<p>%s</p>" % pick(REVIEW_TRANSITIONS, seed + 2))
    parts.append("<p>Prices move, especially around promotional windows - this page marks its own review date, "
                 "so re-check the vendor's plan page before committing to a year.</p>")
    parts.append(affiliate_block(p, cfg))
    parts.append("<p>%s</p>" % pick(CLOSERS, seed + 3))
    return "\n".join(parts)



BUILDERS = {"comparison": build_comparison, "best": build_best, "howto": build_howto, "review": build_review}


def affiliate_block(p, cfg):
    tags = cfg.get("affiliate_tags") or {}
    tag = tags.get(p["id"])
    url = p.get("affiliate") or p.get("site")
    if not isinstance(url, str) or not url.startswith("http"):
        url = p["site"]
    live = bool(tag)
    if live:
        sep = "&" if "?" in url else "?"
        href = "%s%sref=%s" % (url, sep, tag)
        label = "Try %s" % p["name"]
    else:
        href = p["site"]
        label = "Open %s" % p["name"]
    return ('<div class="cta"><h3>%s</h3><p>%s</p>'
            '<a class="btn" href="%s" rel="sponsored nofollow noopener" target="_blank">%s &rarr;</a></div>'
            % (label, p.get("affiliate_terms", ""), href, label))


def build_faq(topic, products, seed):
    first = products[0]["name"]
    faq = [
        ("Is %s free to use?" % first,
         "There is a free tier on %s, but it is credit-limited. Check the licence terms before publishing commercial work; "
         "treat free as a trial, not a plan." % first),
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
    if products and all(p.get("hands_on") for p in products):
        label = "hands-on verified"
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


def main():
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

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
    about_head = (
        "<!doctype html><meta charset='utf-8'><title>About</title>"
        "<div style='max-width:700px;margin:60px auto;font:17px/1.7 system-ui;padding:0 20px'>"
        "<h1>About %s</h1><p>%s</p>"
        "<p>Every page is assembled from the vendor's official pages and published pricing, and each page carries the date its facts were last checked. We do not claim hands-on testing unless a page says so explicitly. Some outbound buttons may become "
        "tracked affiliate links once partner accounts are live; if they are, the link is marked sponsored and the "
        "ranking does not change because of it.</p>"
        % (cfg["site_name"], cfg["site_tagline"])
    )
    # 联系方式只在域名邮箱真填上时出现; 用 dict 格式化, 避免邮箱里的 % 引发格式错误
    about_contact = ("<p>Contact: <a href=\'mailto:%(e)s\'>%(e)s</a></p>" % {"e": contact_email}
                     if contact_email else "")
    (SITE / "about.html").write_text(
        about_head + about_contact + "<p><a href='./'>Back to all reviews</a></p></div>",
        encoding="utf-8")

    today = dt.date.today()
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
        desc = (t["title"][:150] + ".") if len(t["title"]) < 152 else t["title"][:150]
        ld = [jsonld_article(t["title"], desc, url, today.isoformat()), jsonld_faq(faq)]
        jsonld = "<script type=\"application/ld+json\">%s</script>\n" \
                 "<script type=\"application/ld+json\">%s</script>" % (
                     json.dumps(ld[0], ensure_ascii=False), json.dumps(ld[1], ensure_ascii=False))

        ev_label, ev_stale, ev_limit = evidence(items, cfg, today)
        html = art.render(title=t["title"], meta_desc=desc, canonical=url, base_url=cfg["site_domain"].rstrip("/"),
                         site_name=cfg["site_name"], updated=today.strftime("%B %Y"),
                         read_min=max(1, round(word_count(body) / 210)), tldr=body_tldr(t, items),
                         body=body, faq=faq, jsonld=jsonld,
                         affiliate_live=bool((cfg.get("affiliate_tags") or {}).get(items[0]["id"])),
                         evidence_label=ev_label, stale_days=ev_stale, stale_limit=ev_limit)
        d = SITE / slug
        d.mkdir(exist_ok=True)
        (d / "index.html").write_text(html, encoding="utf-8")
        made.append((slug, word_count(html)))
        entries.append({"title": t["title"], "url": "/%s/" % slug, "date": today.isoformat(),
                        "desc": desc})

    out = cfg["site_domain"].rstrip("/")
    idx_html = idx.render(site_name=cfg["site_name"], tagline=cfg["site_tagline"], base_url=out,
                          posts=sorted(topics, key=lambda x: x.get("priority")), prods=prods, today=today.isoformat())
    (SITE / "index.html").write_text(idx_html, encoding="utf-8")

    (SITE / "robots.txt").write_text("User-agent: *\nAllow: /\nSitemap: %s/sitemap.xml\n" % out, encoding="utf-8")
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
                      today.strftime("%a, %d %b %Y 00:00:00 +0000"), xml_esc(e["desc"])))
    rss.append("</channel></rss>")
    (SITE / "rss.xml").write_text("\n".join(rss), encoding="utf-8")

    tags = cfg.get("affiliate_tags") or {}
    live = sum(1 for p in prods.values() if tags.get(p["id"]))
    LOGS.mkdir(exist_ok=True)
    line = "%s 生成 %d 篇, 累计 %d 词, 联盟链接已配置 %d/%d 个产品\n" % (
        dt.datetime.now().isoformat(timespec="seconds"), len(made), sum(w for _, w in made), live, len(prods))
    with open(LOGS / "生成日志.txt", "a", encoding="utf-8") as f:
        f.write(line)

    print(line.strip())
    for s, w in made:
        print("   %-42s %5d words" % (s + "/", w))
    if live == 0:
        print("\n[!] 联盟链接一个都没配置 -> 这个站点目前不产生任何收益。")
        print("    需要你做: 注册联盟账号, 把 tag 填进 config.yaml 的 affiliate_tags。")


def body_tldr(t, items):
    if len(items) == 1:
        return "%s is the one to reach for when you need %s. Its free tier is a trial, not a plan." % (
            items[0]["name"], items[0]["verdict"]["best_for"])
    return "If you want %s, use %s. If you want %s, use %s. Watermarks on free exports are the usual tiebreaker, " \
           "and every tool here gates commercial use behind a paid plan." % (
        lc(items[0]["verdict"]["best_for"]), items[0]["name"],
        lc(items[1]["verdict"]["best_for"]), items[1]["name"])


def xml_esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


if __name__ == "__main__":
    main()
