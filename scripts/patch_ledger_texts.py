# -*- coding: utf-8 -*-
"""重写 murf / elevenlabs 两条 applied_at, 去掉上一次脚本留下的重复文本。"""
import io, re

P = r"C:\Users\矣\Desktop\TT1\海外联盟自动化\data\products.yaml"
raw = io.open(P, "r", encoding="utf-8", newline="").read()

NEW = {
    "murf": ('    applied_at: "2026-11-30 PartnerStack 提交 待审；12-02 13:10 发站内催审；'
             '12-02 15:10 品牌回复 Welcome to the Murf AI partner program = 已批准。'
             '12-02 17:05 后台核对：/home 状态列=已启用；计划侧 绩效/链接/客户/资源 仍标 '
             'Disabled until you agree to terms of service，追踪链接取欢迎消息里的 '
             'get.murf.ai/9py8hi1r0y6e（Murf 出现在 3 篇已发布页）"'),
    "elevenlabs": ('    applied_at: "2026-11-30 PartnerStack 提交 待审；12-02 13:10 发站内催审；'
                   '12-02 17:05 后台复查 /home 状态列仍=申请待处理，顶栏 0 未读通知，无品牌回复'
                   '（ElevenLabs 出现在 2 篇已发布页）"'),
}

lines = raw.split("\n")
anchors = {"murf": "  - id: murf", "elevenlabs": "  - id: elevenlabs"}
idx = {}
for i, l in enumerate(lines):
    for k, a in anchors.items():
        if l.strip() == a.strip():
            idx[k] = i
assert len(idx) == 2, idx

bounds = {"murf": (idx["murf"], idx["elevenlabs"]),
          "elevenlabs": (idx["elevenlabs"], lines.index("  - id: synthesia"))}

for k, (s, e) in bounds.items():
    hits = [i for i in range(s, e) if lines[i].lstrip().startswith("applied_at:")]
    assert len(hits) == 1, (k, hits)
    lines[hits[0]] = NEW[k]

io.open(P, "w", encoding="utf-8", newline="").write("\n".join(lines))
print("applied_at 已重写")
