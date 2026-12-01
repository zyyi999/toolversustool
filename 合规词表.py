# -*- coding: utf-8 -*-
r"""合规词表.py —— 站点守卫与短视频线共用的唯一一份黑名单。

为什么单独一个文件: 词表若在各处各抄一份, 两边迟早漂移(改了站点那份、忘了视频那份)。
单一数据源, 谁要用谁 import。

依据: 合规红线 2(不伪装真人实测)、4(不承诺收益)、8(禁区类目)。
"""
import re

# 未真实执行过的"实测"声明。写具体句式而非词根, 避免误伤诚实表述。
#
# 局限(必须知道): 黑名单只能兜底, 不能穷举。负向测试就抓到过
# "We tested both tools hands-on" 绕过 "tested hands-on" 的情况(词序不同)。
# 所以它是"最后一道网", 不是"保证"。真正守规矩靠写文案时就不写没做过的事;
# 发布前仍要人工读一遍旁白。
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
    r"we tested",
    r"tested on ",  # 12-01 补漏: 原标题 "Tested on Real Clips" 从旧模式全绕过
    r"tested (?:both|each|every|all) ",
    r"hands-on review",
    r"after a (?:week|month|day) of testing",

]

# 允许出现 hands-on 的诚实句式
HONEST = [
    r"we do not claim hands-on",
    r"only describe hands-on use",
    r"hands-on verified",
    r"ai-assisted",
]

# 收益承诺
INCOME_CLAIMS = [
    r"guaranteed income",
    r"earn \$\s?\d",
    r"passive income guaranteed",
    r"\d+x your revenue",
    r"make \$\d+ (?:a|per) day",
    r"no effort required",
]

# 禁区类目
FORBIDDEN_NICHES = [
    r"casino", r"gambling", r"sportsbook", r"porn", r"adult (?:video|site)",
    r"crypto (?:signals|picks)", r"stock tips", r"miracle cure",
    r"weight[- ]loss pill", r"cbd oil", r"diabetes cure", r"payday loan",
]


def violations(text):
    """逐行找违规, 返回 [(类别, 模式, 行号)]。行号从 1 开始。

    逐行而非整页: 同一段里既可能有合法的 "we do not claim hands-on",
    也可能有违规的 "tested hands-on", 整段白名单会互相豁免(实测漏过)。
    """
    hits = []
    for lineno, line in enumerate((text or "").splitlines(), 1):
        low = line.lower()
        if not low.strip():
            continue
        honest_here = any(re.search(h, low) for h in HONEST)
        for pat in FAKE_TESTING:
            if re.search(pat, low) and not honest_here:
                hits.append(("虚假实测声明", pat, lineno))
        for pat in INCOME_CLAIMS:
            if re.search(pat, low):
                hits.append(("收益承诺", pat, lineno))
        for pat in FORBIDDEN_NICHES:
            if re.search(pat, low):
                hits.append(("禁区类目", pat, lineno))
    return hits
