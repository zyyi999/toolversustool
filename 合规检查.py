# -*- coding: utf-8 -*-
r"""合规检查.py —— TT-海外 的合规闸门。零新增依赖(标准库 + 已装 PyYAML)。

为什么需要它: 站点由 生成站点.py 每天在云端自动生成, 措辞一旦写回"我们实测过"
这种没人真做过的话, 就是对外虚假陈述(美国 FTC Act §5)。人工看一遍不可持续,
所以把红线写成可执行的检查, 让 CI 在回写之前拦下。

用法:
  C:\Anaconda3\python.exe 合规检查.py        # 有 FAIL 退出码 1
  daily.yml 在"生成静态站"之后、"回写产物"之前调用本脚本。
"""
import io
import re
import sys
from pathlib import Path

import yaml

# Windows 控制台默认 GBK, 中文与符号会炸; 统一按 UTF-8 输出, 编码不了的字符用替换符
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
DATA = ROOT / "data"

# ---- 1. 未真实执行过的"实测"声明。写的是具体句式, 不是词根, 避免误伤诚实表述 ----
FAKE_TESTING = [
    r"tested hands-on",
    r"written from hands-on use",
    r"we test the tools",
    r"we have tested",
    r"our team tested",
    r"in our testing",
    r"we ran each",
    r"personally tested",
    r"first-hand (?:use|testing)",
    r"after \d+ hours of testing",
    r"hands-on comparisons",
    r"we use(?:d)? (?:every|each) tool",
]

# ---- 2. 收益承诺(红线 4) ----
INCOME_CLAIMS = [
    r"guaranteed income",
    r"earn \$\s?\d",
    r"passive income guaranteed",
    r"\d+x your revenue",
    r"make \$\d+ (?:a|per) day",
    r"no effort required",
]

# ---- 3. 禁区联盟(红线 8) ----
FORBIDDEN_NICHES = [
    r"casino", r"gambling", r"sportsbook", r"porn", r"adult (?:video|site)",
    r"crypto (?:signals|picks)", r"stock tips", r"miracle cure",
    r"weight[- ]loss pill", r"cbd oil", r"diabetes cure", r"payday loan",
]

# ---- 4. 允许出现 hands-on 的诚实句式(白名单) ----
HONEST = [
    r"we do not claim hands-on",
    r"only describe hands-on use",
    r"hands-on verified",
]

fails, warns = [], []


def scan_text(label, text):
    """逐行判定, 不能整页判定。

    教训: 同一页 FAQ 里有一句合法的 "We only describe hands-on use...",
    整页白名单会把别处的 "tested hands-on" 一起豁免掉(负向测试实测漏过)。
    """
    for lineno, line in enumerate(text.splitlines(), 1):
        low = line.lower()
        if not low.strip():
            continue
        honest_here = any(re.search(h, low) for h in HONEST)
        for pat in FAKE_TESTING:
            if re.search(pat, low) and not honest_here:
                fails.append("虚假实测声明 [%s] -> %s:%d" % (pat, label, lineno))
        for pat in INCOME_CLAIMS:
            if re.search(pat, low):
                fails.append("收益承诺 [%s] -> %s:%d" % (pat, label, lineno))
        for pat in FORBIDDEN_NICHES:
            if re.search(pat, low):
                fails.append("禁区类目 [%s] -> %s:%d" % (pat, label, lineno))


def main():
    if not SITE.exists():
        fails.append("site/ 不存在, 先跑 生成站点.py")
        return

    pages = sorted(SITE.rglob("*.html"))
    if not pages:
        fails.append("site/ 里没有 html")
        return

    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    prods = (yaml.safe_load((DATA / "products.yaml").read_text(encoding="utf-8")) or {}).get("products", [])
    tagged = cfg.get("affiliate_tags") or {}

    # A. 逐页扫描
    for f in pages:
        text = f.read_text(encoding="utf-8")
        rel = f.relative_to(SITE).as_posix()
        scan_text(rel, text)
        has_aff_link = 'rel="sponsored' in text or "rel='sponsored" in text
        disclosed = bool(re.search(r"commission|affiliate|disclosure|sponsored", text, re.I))
        if has_aff_link and not disclosed:
            fails.append("页面有 sponsored 链接但无披露: %s" % rel)
        if f.name == "about.html":
            if not re.search(r"affiliate|disclosur|sponsored", text, re.I):
                fails.append("about.html 自身不含披露内容")
        elif "about.html" not in text and "disclosure" not in text.lower():
            fails.append("页面缺 disclosure/about 入口: %s" % rel)

    # B. "hands-on verified" 必须有产品库字段支撑, 否则是凭空出现的标签
    claimed = [f.relative_to(SITE).as_posix() for f in pages
               if "hands-on verified" in f.read_text(encoding="utf-8")]
    supported = any(p.get("hands_on") for p in prods)
    if claimed and not supported:
        fails.append("页面标了 hands-on verified, 但 products.yaml 里没有任何 hands_on 字段: %s"
                     % ", ".join(claimed))

    # C. 空头配置检查: config.yaml 每个键必须在生成器里被引用过
    gen = (ROOT / "生成站点.py").read_text(encoding="utf-8")
    for key in cfg:
        if key not in gen:
            fails.append("空头配置: config.yaml 的 %r 从未被 生成站点.py 读取(承诺无机制)" % key)

    # D. 事实年龄(超窗只告警, 页面会自动显示复核提示)
    import datetime as dt
    limit = int(cfg.get("facts_stale_days") or 90)
    today = dt.date.today()
    for p in prods:
        raw = str(p.get("fetched_at") or "").strip()
        if not raw:
            warns.append("产品 %s 没有 fetched_at" % p.get("id"))
            continue
        try:
            age = (today - dt.date.fromisoformat(raw)).days
        except ValueError:
            warns.append("产品 %s 的 fetched_at 不是 ISO 日期: %s" % (p.get("id"), raw))
            continue
        if age > limit:
            warns.append("产品 %s 事实已 %d 天未复核(>%d), 页面会自动标注" % (p.get("id"), age, limit))

    # E. 联盟 tag 一旦填上, 披露必须同步存在
    live = [k for k, v in tagged.items() if v]
    if live:
        idx = (SITE / "index.html")
        if idx.exists() and not re.search(r"commission|affiliate", idx.read_text(encoding="utf-8"), re.I):
            fails.append("已填联盟 tag %s 但首页无披露" % ", ".join(live))


main()

print("合规检查: 扫描 %d 个页面" % (len(list(SITE.rglob('*.html'))) if SITE.exists() else 0))
for w in warns:
    print("  [!] %s" % w)
if fails:
    for m in fails:
        print("  [FAIL] %s" % m)
    print("结论: 不通过, %d 项" % len(fails))
    sys.exit(1)
print("结论: 通过  无虚假实测声明/无收益承诺/无禁区类目/披露齐全/无空头配置")
