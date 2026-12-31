# -*- coding: utf-8 -*-
import io
lines = [
"【2026-12-28 11:54 联盟复查】Impact 与 PartnerStack 双双读不到：DSphere 浏览器首访 app.impact.com/secure/member/home/mview.ihtml 即 documentStatus=403、URL 跳 login.user，页面为 Cloudflare「正在进行安全验证」+「浏览器扩展或网络配置不兼容」横幅；dash.partnerstack.com/home 同样 403 + 同一验证页。按红线未勾验证框、未重试、未碰密码、未发任何消息；直连复测 app.impact.com/login.user=403、/murfai/messages=403、/elevenlabsinc/messages=403。故 PixVerse/Colossyan/Hailuo/Kling + Murf/ElevenLabs 六家本轮状态 unknown（连续第 4 轮读不到，非「仍待审」结论）。",
"IndexNow: 已提交 13 条 HTTP=200",
"联盟台账：0 新批准、0 拒绝、0 品牌回复（后台不可达，非确认无变化），本轮无接线动作；data/products.yaml 解析复核 affiliate_url=2/13（PixVerse、Murf），earnings.csv 末行仍为 2026-12-09，收益 $0 无变化。",
"GSC 7 天（上次更新日期=3 小时前，图表区间 12-20~12-26）实读 展示 19 / 点击 0 / 平均排名 52，较上轮 12-27(21/0/48.3)：展示 -2、点击持平 0、平均排名恶化 3.5；区间内热门查询 hailuo ai vs kling ai 5 展示、colossyan vs synthesia 2，其余均 1，点击全 0（样本极小，不作趋势结论）。",
"GSC 索引（上次更新日期 2026-12-25，快照已从连续 4 轮的 12-21 前进到 12-25，仍为滞后快照非今日）：已编入索引 13 / 未编入索引 6 / 4 个原因，三项数字较上轮全部持平；未编入明细：网页会自动重定向 3 + 被 noindex 标记 1 + 已被 robots.txt 屏蔽 1 + 备用网页（有适当的规范标记）1 + 已抓取尚未编入 0。",
"sitemap 对账：线上 curl=13 个 <loc>、lastmod 2026-12-27、HTTP 200；本地 rebase 后同为 CI 构建 e7158aa 的 13 条，逐行去行尾差异后 SHA-256=4ed2644a… 与线上完全一致（差异仅 CRLF vs LF，core.autocrlf=true），本地 site\\ 14 个 index.html=首页+11 内容页+2 个 /go/ 跳转页（不进 sitemap），about 为单文件 → 内容页 13=sitemap 13。同步：任务开始即 git fetch，origin/main 领先 1（e7158aa build: 2026-12-27 自动生成），已 git pull --rebase --autostash fast-forward、无 merge commit；IndexNow 判定用工作区文件 SHA，b6ece4f6→93997a07 不同才跑 IndexNow提交.py（HTTP 200，新 hash 已写回 logs\\indexnow_lasthash.txt）；本轮只改 logs\\联盟复查.txt 与 logs\\indexnow_lasthash.txt，未碰 logs\\联盟复查运行日志.txt（归外层脚本，会话未追加任何行），未碰 data/products.yaml 与 site\\；今日非 1 号，RDAP 域名与账号季度巡检按规则跳过。",
]
io.open("logs/联盟复查.txt", "w", encoding="utf-8", newline="\r\n").write("\r\n".join(lines) + "\r\n")
print("WROTE lines=%d" % len(lines))
