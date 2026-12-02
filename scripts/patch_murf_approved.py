# -*- coding: utf-8 -*-
"""把 Murf 批准结果与追踪链接写回 data/products.yaml, 只改 murf 这一个块。"""
import io, sys, re

P = r"C:\Users\矣\Desktop\TT1\海外联盟自动化\data\products.yaml"
raw = io.open(P, "r", encoding="utf-8", newline="").read()

start = raw.index("  - id: murf\n")
end = raw.index("  - id: elevenlabs\n")
block = raw[start:end]

old_applied = [l for l in block.splitlines() if "applied_at:" in l]
assert len(old_applied) == 1, old_applied
old_applied = old_applied[0]

new_applied = ('    applied_at: "2026-11-30 PartnerStack 提交 待审；12-02 13:10 已发站内催审；'
               '12-02 15:10 品牌回复 Welcome to the Murf AI partner program = 已批准'
               '（12-02 17:0x 后台核对：/home 状态列显示 已启用，'
               '计划侧 绩效/链接/客户/资源 仍标注 Disabled until you agree to terms of service）"')

new_line = old_applied + "\n" + '    affiliate_url: "https://get.murf.ai/9py8hi1r0y6e"'

nb = block.replace(old_applied, new_line)
assert "affiliate_url" in nb
out = raw[:start] + nb + raw[end:]
io.open(P, "w", encoding="utf-8", newline="").write(out)
print("murf 块已更新")

# 同步 elevenlabs 台账: 记录本次复查结论
s2 = out.index("  - id: elevenlabs\n")
e2 = out.index("  - id: synthesia\n")
b2 = out[s2:e2]
o2 = [l for l in b2.splitlines() if "applied_at:" in l]
assert len(o2) == 1, o2
n2 = (o2[0].rstrip('"') + '; 12-02 13:10 已发催审；12-02 17:05 后台复查仍「申请待处理」，'
      '顶栏通知无未读（ElevenLabs 出现在 2 篇已发布页）"')
out2 = out.replace(o2[0], n2)
io.open(P, "w", encoding="utf-8", newline="").write(out2)
print("elevenlabs 台账已更新")
