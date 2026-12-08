# -*- coding: utf-8 -*-
r"""设计检查.py —— 把"模板味"和"视觉不实"变成可执行的检查。

为什么需要它: 合规词表.py 管住了语言(没跑过就不许写 tested), 但**画面同样能撒谎**——
给没跑过的工具配一张 stock 图、放一个占位符, 和写"我们实测过"是同一类问题。
另外 frontend-design 那份"AI 生成设计清单"有用, 但靠人自觉记不住,
所以把其中**能机械判定**的条目写成检查, 像 合规检查.py 一样挂在 CI 上。

分级(重要):
  FAIL  = 不实或不可访问: 假图/占位图、无 alt、给没真实素材的产品挂画面、缺 viewport
  STYLE = 模板味: ALL-CAPS 小标签、· 串 meta、箭头挂链接、渐变、大圆角、软阴影、等宽装数据感
  STYLE 默认不让 CI 变红, 只打印计数——否则现有页面会一直卡住构建。
  重构定稿后加 --strict, STYLE 也计入失败。

用法:
  C:\Anaconda3\python.exe 设计检查.py
  C:\Anaconda3\python.exe 设计检查.py --strict
"""
import argparse
import re
import sys
from pathlib import Path

import yaml

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
DATA = ROOT / "data"

PLACEHOLDER_PATTERNS = [
    r"picsum\.photos", r"unsplash", r"placeholder", r"via\.placeholder",
    r"dummyimage", r"loremflickr", r"placehold\.co", r"placekitten",
]

REAL_MEDIA_KEY = "media_verified"

fails, styles = [], []


def css_decls(text):
    """粗解析 CSS: 返回 [(选择器, 声明串)]。够用于找 tell, 不需要完整 CSS 引擎。"""
    out = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", text):
        sel = re.sub(r"\s+", " ", m.group(1)).strip()
        if sel.startswith("@") or not sel:
            continue
        out.append((sel, m.group(2)))
    return out


def scan_css(label, css):
    for sel, decl in css_decls(css):
        flat = decl.replace(" ", "")
        if "text-transform:uppercase" in flat:
            add_style("%s CSS 大写小标签: %s" % (label, sel[:60]))
        if re.search(r"border-radius:\s*(?!0|1px|2px)\d+(\.\d+)?px", decl):
            add_style("%s CSS 大圆角: %s" % (label, sel[:45]))
        if re.search(r"(linear|radial)-gradient", decl):
            add_style("%s CSS 渐变装饰: %s" % (label, sel[:45]))
        if "box-shadow" in decl:
            add_style("%s CSS 软阴影: %s" % (label, sel[:45]))
        if re.search(r"font-family:[^;]*(monospace|ui-monospace)", decl, re.I):
            add_style("%s CSS 等宽字体: %s" % (label, sel[:45]))


def check_div_balance(label, html, fails):
    u"""整页 <div 与 </div> 计数必须相等。12-07 自查抓到: 凭证带模板行被多加了一个
    </div>——浏览器宽容, 渲染图看不出来, 但结构已经坏了。渲染图看不见的错, 交给闸门。"""
    opens = len(re.findall(r"<div\b", html))
    closes = html.count("</div>")
    if opens != closes:
        fails.append("%s: div 开闭不平 (开 %d / 闭 %d)" % (label, opens, closes))


def scan_html(label, html, verified, base_dir):
    urls = re.findall(r"(?:src|href|poster)=[\"\']([^\"\']+)[\"\']", html, re.I)
    urls += re.findall(r"url\(([^)]+)\)", html, re.I)
    for u in urls:
        for pat in PLACEHOLDER_PATTERNS:
            if re.search(pat, u, re.I):
                add_fail("%s 引用占位/图库素材 %s —— 视觉不实" % (label, u[:70]))
                break

    for m in re.finditer(r"<img\b[^>]*>", html, re.I):
        tag = m.group(0)
        if "alt=" not in tag.lower():
            add_fail("%s <img> 没有 alt: %s" % (label, tag[:70]))
        else:
            alt = re.search(r"alt=[\"']([^\"']*)[\"']", tag)
            if alt and not alt.group(1).strip():
                add_fail("%s <img> alt 为空: %s" % (label, tag[:70]))

    for m in re.finditer(r"<img\b[^>]*?src=['\"]([^'\"]+)['\"]", html):
        src = m.group(1)
        if src.startswith(("http:", "https:", "data:")):
            continue
        # 站点用的是根相对路径(/media/x.jpg), 必须按站点根解析后再查,
        # 否则"图片必须存在"这条对真实产物形同虚设。
        # 资源现在带 ?v=内容哈希, 解析文件前必须先把查询串剥掉,
        # 不然每个带版本的图片都会被误判成"文件不存在"(实测一次报出 41 条)。
        clean = src.split("?")[0]
        target = (SITE / clean.lstrip("/")) if clean.startswith("/") else (base_dir / clean)
        if not target.exists():
            add_fail("%s 图片文件不存在: %s —— 坏图和假图是同一种谎" % (label, src))  # noqa

    for m in re.finditer(r'''(?:src|href|poster)=["\'](/media/[^"\']+)|"contentUrl":"https?://[^"/]+(/media/[^"]+)"''', html):
        path = (m.group(1) or m.group(2)).split("?")[0]
        # 以前只剥 .mp4/.jpg/.jpeg/.png/.webp, 音频文件(12-07 上线的 elevenlabs.mp3)
        # 剥不掉扩展名, 于是被当成"未确认有真实素材的产品"误报。改成剥任意扩展名。
        pid = re.sub(r"\.[a-z0-9]+$", "", path.rsplit("/", 1)[-1]).lower()
        if pid not in verified:
            add_fail("%s 给未确认有真实素材的产品挂了画面: %s (需标 %s: true)"
                     % (label, path, REAL_MEDIA_KEY))

    for m in re.finditer(r"<a\b[^>]*>(?:(?!<\/a>).)*?(?:→|&rarr;)\s*</a>", html, re.S):
        add_style("%s 链接结尾带箭头: %s" % (label, re.sub(r"\s+", " ", m.group(0))[:70]))

    for m in re.finditer(r"<(?:p|div|span)\b[^>]*class=\"[^\"]*(meta|byline|k\b)[^\"]*\"[^>]*>(.*?)</(?:p|div|span)>", html, re.S):
        txt = re.sub(r"<[^>]+>", "", m.group(2))
        if txt.count("·") >= 3:
            add_style("%s meta 用 · 串了 %d 段: %s" % (label, txt.count("·"), re.sub(r"\s+", " ", txt)[:70]))

    if re.search(r">\s*0[1-9]\s*<", html):
        add_style("%s 出现 01/02 式序号装饰" % label)

    if "<title>" in html and "viewport" not in html:
        add_fail("%s 缺 viewport meta —— 手机端会截断" % label)

    if re.search(r"background:\s*#0[bB][bB][bB][bB]\b", html) or re.search(r"background:\s*#111\b", html):
        add_style("%s 用 tinted near-black 代替黑" % label)

    for m in re.finditer(r"<style[^>]*>(.*?)</style>", html, re.S):
        scan_css(label, m.group(1))


def add_fail(msg):
    fails.append(msg)


def add_style(msg):
    styles.append(msg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="模板味也计入失败")
    ap.add_argument("target", nargs="?", default=None, help="扫描目录, 默认 site/; 重构期可指 设计稿/")
    args = ap.parse_args()
    global SITE
    if args.target:
        SITE = Path(args.target).resolve()

    if not SITE.exists():
        print("[FAIL] site/ 不存在, 先跑 生成站点.py")
        sys.exit(1)

    verified = set()
    prods = (yaml.safe_load((DATA / "products.yaml").read_text(encoding="utf-8")) or {}).get("products", [])
    for p in prods:
        if p.get(REAL_MEDIA_KEY):
            verified.add(str(p["id"]).lower())

    pages = sorted(SITE.rglob("*.html"))
    for f in pages:
        _html = f.read_text(encoding="utf-8")
        scan_html(f.relative_to(SITE).as_posix(), _html, verified, f.parent)
        check_div_balance(f.relative_to(SITE).as_posix(), _html, fails)

    for f in sorted(SITE.rglob("*.css")):
        scan_css(f.relative_to(SITE).as_posix(), f.read_text(encoding="utf-8"))

    print("设计检查: 扫描 %d 个页面, 已确认真实素材的产品 %d 个" % (len(pages), len(verified)))
    for m in fails:
        print("  [FAIL] %s" % m)
    for m in styles[:25]:
        print("  [STYLE] %s" % m)
    if len(styles) > 25:
        print("  [STYLE] ...另有 %d 条未列出" % (len(styles) - 25))

    print("计数: FAIL %d 条, STYLE %d 条 (上面最多列 25 条)" % (len(fails), len(styles)))
    if fails:
        print("结论: 不通过, 不实/不可访问 %d 项" % len(fails))
        sys.exit(1)
    if styles and args.strict:
        print("结论: 不通过(strict), 模板味 %d 项" % len(styles))
        sys.exit(1)
    tail = ("  | 模板味 %d 条待清" % len(styles)) if styles else ""
    print("结论: 通过  无占位假图/画面均有真实素材/alt 齐全/有 viewport" + tail)


main()
