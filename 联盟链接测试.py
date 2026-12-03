# -*- coding: utf-8 -*-
r"""联盟链接回归测试：跑法 C:\Anaconda3\python.exe 联盟链接测试.py

盯的是 affiliate_block 生成的那段 CTA + T-003 的 /go/ 跳转层。规则：
  - 填了 affiliate_url 就整条原样用（各平台追踪参数名不同，这是唯一安全的填法）
  - 只有 affiliate_tags 时才拼 ?ref=<tag>，仅适用于确认用 ref 的厂商
  - 都没配就退回官网，且不能被判成"已配置"（否则页面谎称 affiliate funded）
  - rel="sponsored nofollow noopener" 任何情况下都不能丢（联盟披露红线）
  - 接了联盟的产品：文章页只出 /go/<id>/，真实链接只出现在 go 页里
  - go 页必须 noindex + 0 秒 meta refresh + 带 rel 的兜底 <a>
2026-12-02 就是这条测试抓出了 affiliate_url 非法时 configured 仍为 True 的不一致。
"""
import importlib.util, re, sys

spec = importlib.util.spec_from_file_location("gen", "生成站点.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

p = {"id": "kling", "name": "Kling AI", "site": "https://kling.ai",
     "affiliate": "https://klingai.com/affiliate", "affiliate_terms": "x",
     "facts": {"paid_from": "$10"}, "verdict": {"not_built_for": "y"}}

cases = [
    ("都没配", {}, dict(p)),
    ("只有 tag", {"affiliate_tags": {"kling": "abc123"}}, dict(p)),
    ("只有整条链接", {"affiliate_tags": {}},
        dict(p, affiliate_url="https://klingai.com/g/checkout?im_ref=9999")),
    ("两者都有(整条优先)", {"affiliate_tags": {"kling": "abc123"}},
        dict(p, affiliate_url="https://partnerstack.com/via=xyz?fprl=1")),
    ("affiliate_url 不是 http", {"affiliate_tags": {}}, dict(p, affiliate_url="javascript:alert(1)")),
]
bad = 0
for name, cfg, prod in cases:
    html = m.affiliate_block(prod, cfg)
    href = re.search(r'href="([^"]+)"', html).group(1)
    conf = m.aff_configured(prod, cfg)
    rel_ok = 'rel="sponsored nofollow noopener"' in html
    print("%-18s -> configured=%-5s rel_ok=%-5s href=%s" % (name, conf, rel_ok, href))
    if not rel_ok:
        bad += 1; print("   [FAIL] 联盟披露 rel 丢了")

# T-003 之后分两层核对：文章页 CTA 指向站内 /go/<id>/，
# 真实联盟链接由 go 页承载。两层都必须验，少一层就会漏掉"跳转页没带 rel"这种事故。
page_expect = {
    "都没配": "https://kling.ai",
    "只有 tag": "/go/kling/",
    "只有整条链接": "/go/kling/",
    "两者都有(整条优先)": "/go/kling/",
    "affiliate_url 不是 http": "https://kling.ai",
}
outbound_expect = {
    "都没配": None,
    "只有 tag": "https://klingai.com/affiliate?ref=abc123",
    "只有整条链接": "https://klingai.com/g/checkout?im_ref=9999",
    "两者都有(整条优先)": "https://partnerstack.com/via=xyz?fprl=1",
    "affiliate_url 不是 http": None,
}
for name, cfg, prod in cases:
    got = re.search(r'href="([^"]+)"', m.affiliate_block(prod, cfg)).group(1)
    if got != page_expect[name]:
        bad += 1; print("[FAIL] %s 文章页 CTA 期望 %s 实得 %s" % (name, page_expect[name], got))
    want_conf = outbound_expect[name] is not None
    if m.aff_configured(prod, cfg) != want_conf:
        bad += 1; print("[FAIL] %s configured 判定错" % name)
    out = m.affiliate_outbound(prod, cfg)
    if out != outbound_expect[name]:
        bad += 1; print("[FAIL] %s 真实外链期望 %s 实得 %s" % (name, outbound_expect[name], out))
    if out:
        go = m.build_go_page(prod, out)
        if 'rel="sponsored nofollow noopener"' not in go:
            bad += 1; print("[FAIL] %s go 页兜底链接丢了 rel" % name)
        if out.replace("&", "&amp;") not in go:
            bad += 1; print("[FAIL] %s go 页没跳向真实链接" % name)
        if 'content="noindex' not in go:
            bad += 1; print("[FAIL] %s go 页没标 noindex，会污染收录" % name)
        if 'content="0; url=' not in go:
            bad += 1; print("[FAIL] %s go 页没有 0 秒跳转" % name)

print("\n结果:", "全部通过" if bad == 0 else "%d 处失败" % bad)
sys.exit(1 if bad else 0)
