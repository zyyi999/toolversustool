# -*- coding: utf-8 -*-
"""追加 D-119/D-120 到 decisions.md, 并同步 overseas.md 与 affiliate-ops 台账副本的状态行。"""
import io, sys

DEC = r"C:\Users\矣\.codex\skills\bafang-laicai\references\decisions.md"
OV  = r"C:\Users\矣\.codex\skills\bafang-laicai\references\overseas.md"
PT  = r"C:\Users\矣\.codex\skills\affiliate-ops\references\平台与入口.md"

def read(p):
    return io.open(p, encoding="utf-8", newline="").read()

def write(p, s):
    io.open(p, "w", encoding="utf-8", newline="").write(s)

# ---------- decisions.md: 只追加 ----------
d = read(DEC)
assert "D-119" not in d and "D-120" not in d
if not d.endswith("\n"):
    d += "\n"
rows = [
 "| D-119 | D-119 **12-02 17:10 联盟复查定案：Murf 已批准并完成接线上线，其余五条状态见内。** "
 "① Murf(PartnerStack)：15:10 站内欢迎消息 `Welcome to the Murf AI partner program` + `/home` 状态列「已启用」双证；"
 "个人推荐链接 `get.murf.ai/9py8hi1r0y6e` **原样**写进 `data/products.yaml` 的 `affiliate_url`(不是 config.yaml 的 tags)；"
 "重生成后 3 个 Murf 页面 CTA 换成该链接，`affiliate_live` 生效使 `Editorial note...nothing here earns anything` 按模板设计自动消失；"
 "四道闸门(联盟链接测试→生成站点→合规检查→设计检查)全绿，`89ad0f6` 已 push，生成日志转为 **1/11 已配置**。"
 "② 催审实际发出时间是 **13:10**(消息线程时间戳)，台账原记 13:12 以站内为准更正。"
 "③ ElevenLabs(PartnerStack) 17:05 复查仍「申请待处理」，顶栏 0 未读通知 = 无品牌回复；今天已催过一次，**同一家不连催**。"
 "④ Impact 四条(PixVerse/Colossyan/Hailuo/Kling)**这次没读到**：`app.impact.com` 被 Cloudflare「请验证您是真人」挡在 `login.user`"
 "(程序化 set-checkbox 必被拒，只能人点)，且 17:07 起出口线路同时劣化 → 四条仍按台账算「待审」，未推翻也不许当作被拒。"
 "⑤ **已批准 != 全解锁**：Murf 计划的 绩效/链接/客户/资源 带 `Disabled until you agree to terms of service`，"
 "同意条款属法务动作，**Agent 不代点**，需用户本人在后台点一次。 | DSphere 实测 /home + /murfai/messages/team + 四闸门 + git 2026-12-02 17:12 |",
 "| D-120 | D-120 **12-02 17:05 出口线路复测：又是「节点坏、直连通」那一型(同 D-71)，push 必须显式清掉两级代理键。** "
 "同一台机器对同一批域名做 TLS 探测：直连 `github.com`/`dash.partnerstack.com`/`app.impact.com` 三个全部 TLSv1.3 握手成功；"
 "走 `127.0.0.1:7897` 三个全部 `SSL: UNEXPECTED_EOF_WHILE_READING` —— CONNECT 能通而 TLS 被断 = 节点/线路问题不是账号问题，"
 "**换节点要换地区**(D-107)。连带表现：DSphere 报 `local-network-slow`(19/19 请求失败) + 新开标签 `ERR_CONNECTION_CLOSED`，浏览器读后台同时不可用。"
 "**能用的命令**：`git -c \"http.https://github.com.proxy=\" -c http.proxy= push` 一次成功；裸 `git push` 报 `schannel: failed to receive handshake`。"
 "另注：当前**生效配置**里 `http.https://github.com.proxy` 的值是 `http://127.0.0.1:7897`(非空)，所以 D-78「只用默认配置」在节点坏的那阵要按本条临时绕过。 "
 "| scripts\\probe_tls.py 实测 + push 89ad0f6 2026-12-02 17:12 |",
]
write(DEC, d + "\n".join(rows) + "\n")
print("decisions.md 追加 D-119/D-120")

# ---------- overseas.md: 状态行 ----------
o = read(OV)
old_murf = "| Murf | PartnerStack | 20%×24 月 | pending |"
assert old_murf in o, "Murf 行没对上"
new_murf = ("| Murf | PartnerStack | 20%×24 月 | **已批准 12-02 15:10**，链接 `get.murf.ai/9py8hi1r0y6e` 已接进站点(D-119)；"
            "后台仍需本人同意服务条款才解锁 链接/绩效 |")
o = o.replace(old_murf, new_murf)
old_el = "| ElevenLabs | PartnerStack | 22%×12 月 | pending |"
if old_el in o:
    o = o.replace(old_el, "| ElevenLabs | PartnerStack | 22%×12 月 | pending；12-02 13:10 已催审，17:05 复查无回复，不连催 |")
l18 = "- 已交：Murf pending（20%×24 月）、ElevenLabs pending（22%×12 月）、PixVerse 16:36 提交成功（走直链）"
if l18 in o:
    o = o.replace(l18, "- 已交：**Murf 已批准（20%×24 月，12-02 15:10，链接已接进站点）**、"
                       "ElevenLabs pending（22%×12 月，12-02 已催审）、PixVerse 11-30 16:36 提交成功（走直链）")
write(OV, o)
print("overseas.md 状态行已同步")

# ---------- affiliate-ops 平台与入口.md: 副本 ----------
p = read(PT)
old = "| Murf AI | PartnerStack | — | 2026-11-30（时刻未记录） | 申请待处理；12-02 13:12 已催审 |"
assert old in p, "PS 表 Murf 行没对上"
p = p.replace(old, "| Murf AI | PartnerStack | — | 2026-11-30 | **12-02 15:10 已批准**；13:10 催审已发；"
                    "追踪链接 `get.murf.ai/9py8hi1r0y6e` 已写进 products.yaml 的 affiliate_url |")
old2 = "| Eleven Labs Inc. | PartnerStack | — | 2026-11-30（时刻未记录） | 申请待处理；12-02 13:12 已催审 |"
assert old2 in p, "PS 表 ElevenLabs 行没对上"
p = p.replace(old2, "| Eleven Labs Inc. | PartnerStack | — | 2026-11-30 | 申请待处理；12-02 13:10 已催审，17:05 复查无回复 |")
write(PT, p)
print("平台与入口.md 副本已同步")
