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

import importlib.util as _ilu
_spec = _ilu.spec_from_file_location("合规词表", str(ROOT / "合规词表.py"))
_words = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_words)
FAKE_TESTING = _words.FAKE_TESTING
INCOME_CLAIMS = _words.INCOME_CLAIMS
FORBIDDEN_NICHES = _words.FORBIDDEN_NICHES
HONEST = _words.HONEST
fails, warns = [], []


def scan_text(label, text):
    """逐行判定, 不能整页判定。

    教训: 同一页 FAQ 里有一句合法的 "We only describe hands-on use...",
    整页白名单会把别处的 "tested hands-on" 一起豁免掉(负向测试实测漏过)。
    """
    for kind, pat, lineno in _words.violations(text):
        fails.append("%s [%s] -> %s:%d" % (kind, pat, label, lineno))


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

    # F. 联系方式: 域名邮箱填了就必须真出现在 about.html; 联盟通电后必须有联系方式
    contact = (cfg.get("contact_email") or "").strip()
    about = (SITE / "about.html")
    about_text = about.read_text(encoding="utf-8") if about.exists() else ""
    if contact and ("mailto:" + contact) not in about_text:
        fails.append("config 有 contact_email=%s 但 about.html 没渲染出来(空头配置)" % contact)
    if live and "mailto:" not in about_text:
        fails.append("已有联盟 tag %s 对外赚钱, 但站点无任何联系方式" % ", ".join(live))
    if not contact:
        warns.append("contact_email 为空: 站点无对外联系方式, 部分联盟申请会被卡(域名邮箱生效后填上)")


    # G. 未核实值裸奔检查(D-136②, 源自 2026-12-02 外部评审铁证三)。
    #    用户可见文本出现 "not verified"/"needs_signup" 即 FAIL。
    #    修法不是删词掩盖: 表格未核实单元格渲染 "—" 加表注,
    #    行文写 "unconfirmed as of <fetched_at>"。逐行计数(教训 D-40)。
    unv = []
    for f in pages:
        raw = f.read_text(encoding="utf-8")
        body = re.sub(r"<!--.*?-->", " ", raw, flags=re.S)  # HTML 注释不算用户可见
        rel = f.relative_to(SITE).as_posix()
        for lineno, line in enumerate(body.splitlines(), 1):
            low = line.lower()
            n = low.count("not verified") + low.count("needs_signup")
            for k in range(n):
                unv.append("%s:%d" % (rel, lineno))
    if unv:
        fails.append("用户可见文本含未核实占位值 %d 处(D-136②): %s"
                     % (len(unv), ", ".join(unv[:8]) + (" ..." if len(unv) > 8 else "")))


    # H. 首屏大字不许说没做过的实测(法律红线 2)。
    #    只管 .pull 那一块: build_slabs 里的数字是从真跑过的条目算出来的, 结构上
    #    安全; 2026-12-03 实测出问题的是 pull 里钉死的"同一天同一个免费账号跑了
    #    三条"—— 六个对比页里五个一家都没跑过, 两家的页面也照写 Three。
    #    B 段只认字面 "hands-on verified", 抓不到这种句子, 所以单独立一段。
    topics_raw = yaml.safe_load((DATA / "topics.yaml").read_text(encoding="utf-8")) or {}
    topic_by_slug = {t["slug"]: t for t in topics_raw.get("topics", []) if t.get("slug")}
    NUMWORD = {"two": 2, "three": 3, "four": 4, "five": 5}
    weak = []
    for f in pages:
        slug = f.parent.name
        t = topic_by_slug.get(slug)
        if not t:
            continue
        m = re.search(r'<div class="pull">(.*?)</div>',
                      f.read_text(encoding="utf-8"), re.S)
        if not m:
            continue
        pull = m.group(1).lower()
        # 检测词跟着措辞走: 2026-12-07 把 "same free account" 改成
        # "each on a free account"（三家积分 60/150/66，是三个厂商各自的账号，
        # 不可能是同一个账号）。旧词留着是为了逮历史残留，新词加进来是为了这个闸门不瞎。
        claims_test = any(k in pull for k in ("same free account", "each on a free account",
                                              "same prompt", "same brief"))
        if not claims_test:
            continue
        by_id = {p["id"]: p for p in prods}
        its = [by_id[i] for i in t.get("products", []) if i in by_id]
        # 判据与合同对齐: hands_on 才是「我们真的用过」的唯一凭据字段。
        # 只看 run 会要求有画面记录才算跑过, 语音工具没画面就被误判成没跑(2026-12-07 实测)。
        ran = [p for p in its if p.get("hands_on") or p.get("run")]
        if len(ran) != len(its):
            weak.append("%s: pull 声称同一 prompt/账号实测, 实际只有 %d/%d 真跑过" % (slug, len(ran), len(its)))
        for w, num in NUMWORD.items():
            if (w + " different") in pull and num != len(its):
                weak.append("%s: pull 写 %s different, 本页实际 %d 家" % (slug, w, len(its)))
    if weak:
        fails.append("首屏大字与实测证据不符(红线 2): %s" % "; ".join(weak[:6]))

    # H2. 整页范围再查一遍"我们做了文件/渲染队列/第二条片子"这类说法。
    #     OPENERS/CLOSERS 已按证据分池, 这条是兜底: 以后谁改了池子或加了新句式,
    #     没跑过的页面再说这种话就红。招牌页(3/3 真跑)允许。
    FILE_CLAIMS = ("came out of a file", "a file we made", "files we made",
                   "in a file explorer", "the render queue", "usually on clip two",
                   "identical in a screenshot", "each on a free account")
    by_id2 = {p["id"]: p for p in prods}
    over = []
    for f in pages:
        t = topic_by_slug.get(f.parent.name)
        if not t:
            continue
        low = f.read_text(encoding="utf-8").lower()
        hits = [k for k in FILE_CLAIMS if k in low]
        if not hits:
            continue
        its = [by_id2[i] for i in t.get("products", []) if i in by_id2]
        if not its or len([p for p in its if p.get("hands_on") or p.get("run")]) != len(its):
            over.append("%s -> %s" % (f.relative_to(SITE).as_posix(), ", ".join(hits)))
    if over:
        fails.append("未全部实测的页面使用了「我们做了文件」类说法(红线 2): %s" % "; ".join(over[:6]))

    # I. 同页自相矛盾检查。2026-12-07 的 bug 正是这个形态: murf-vs-elevenlabs 首屏写
    #    "Nobody here has opened either one", 同页 masthead 却写 "hands-on verified" ——
    #    因为生成器把"跑没跑过"的判据错接到了 run_items(要求有画面)上, 语音工具没画面
    #    就被算成没跑过。人眼读一遍能发现, 但只有写进闸门才不会下次再犯(D-209② 的教训)。
    contra = []
    for f in pages:
        t = topic_by_slug.get(f.parent.name)
        if not t:
            continue
        its = [by_id2[i] for i in t.get("products", []) if i in by_id2]
        if not its:
            continue
        ran = [p for p in its if p.get("hands_on") or p.get("run")]
        low = f.read_text(encoding="utf-8").lower()
        pm = re.search(r'<div class="pull">(.*?)</div>', low, re.S)
        pull = pm.group(1) if pm else ""
        if "nobody here has opened" in pull and ran:
            contra.append("%s: 首屏说没人打开过, 实际 %d/%d 有 hands_on" % (
                f.parent.name, len(ran), len(its)))
        if "hands-on verified" in low and not ran:
            contra.append("%s: 标了 hands-on verified, 但没有任何 hands_on 字段" % f.parent.name)
        if "each on a free account" in pull and len(ran) != len(its):
            contra.append("%s: 说每家都在免费账号跑过, 实际只 %d/%d" % (
                f.parent.name, len(ran), len(its)))
        if any(k in low for k in ("the render queue", "usually on clip two")) and \
                not all(p.get("category") == "ai_video" for p in its):
            contra.append("%s: 非视频品类却用了渲染队列/第二条片子的说法" % f.parent.name)
    if contra:
        fails.append("同页证据自相矛盾: %s" % "; ".join(contra[:6]))

main()

print("合规检查: 扫描 %d 个页面" % (len(list(SITE.rglob('*.html'))) if SITE.exists() else 0))
for w in warns:
    print("  [!] %s" % w)
if fails:
    for m in fails:
        print("  [FAIL] %s" % m)
    print("结论: 不通过, %d 项" % len(fails))
    sys.exit(1)
print("结论: 通过  无虚假实测声明/无收益承诺/无禁区类目/披露齐全/无空头配置/无裸奔未核实值/实测声明有证据")
