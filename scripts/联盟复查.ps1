# TT-海外 联盟每日复查（由任务计划程序 11:15 触发，非常驻）
$ErrorActionPreference = "Continue"
$proj  = "C:\Users\矣\Desktop\TT1\海外联盟自动化"
$log   = Join-Path $proj "logs\联盟复查运行日志.txt"
$raw   = Join-Path $proj "logs\联盟复查_raw.txt"
$pfile = Join-Path $proj "scripts\联盟复查_prompt.txt"

# 编码修正（2026-12-10，D-241）：计划任务的 powershell 在中文 Windows 上按系统 OEM(cp936/GBK)
# 解码子进程的 UTF-8 输出，导致报告里的中文变成 GBK 乱码；同时 stderr 与模型中间旁白被灌进正文。
# 报告正文一律以无头会话自己写的 logs\联盟复查.txt 为准，运行日志只留时间戳与退出码。
$utf8 = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = $utf8
try { [Console]::OutputEncoding = $utf8 } catch { }
try { [Console]::InputEncoding  = $utf8 } catch { }

# 守卫：桌面应用（模型网关 15721）没开着就跳过，不白跑
if (-not (Get-NetTCPConnection -LocalPort 15721 -State Listen -ErrorAction SilentlyContinue)) {
    "[$(Get-Date -Format 'yyyy-MM-dd HH:mm')] SKIPPED: Codex 应用未运行(15721 未监听)" | Add-Content $log -Encoding UTF8
    exit 0
}

# 当日去重（2026-12-12 加，配合新增的登录补跑触发器）：
# 背景：任务原为每天 11:15 触发，StartWhenAvailable=True，但 12-12 实测机器 11:44 才开机，
#       错过的那次并未补跑（NextRunTime 直接跳到次日），整日无复查且无人察觉。
#       故新增 AtLogOn 触发器兜底；本段保证同一天最多真跑一次，避免 11:15 与登录各跑一遍。
$todayTag = "[" + (Get-Date -Format 'yyyy-MM-dd')
if ((Test-Path $log) -and ((Get-Content $log -Encoding UTF8 | Select-String -SimpleMatch ($todayTag)).Count -gt 0)) {
    "[$(Get-Date -Format 'yyyy-MM-dd HH:mm')] SKIPPED: 今日已有运行记录（登录补跑去重）" | Add-Content $log -Encoding UTF8
    exit 0
}

"[$(Get-Date -Format 'yyyy-MM-dd HH:mm')] START" | Add-Content $log -Encoding UTF8

# prompt 走 stdin，避免多行参数被 cmd 包装层截断
$out = (Get-Content $pfile -Raw -Encoding UTF8) | codex exec --skip-git-repo-check --dangerously-bypass-approvals-and-sandbox --cd $proj - 2>&1
$rc = $LASTEXITCODE

# 原始输出（含 stderr 与中间旁白）单独落盘，便于排查，不再混进运行日志正文
if ($out) { ($out | Select-Object -Last 200) | Set-Content $raw -Encoding UTF8 }
# 报告缺失守卫（2026-12-10，D-242）：无头会话有时无视「必须落盘」指令，只把报告输出到 stdout，
# 导致 logs\联盟复查.txt 停留在上一天而无人察觉。此处强制校验并留痕，让失败可见。
$rep = Join-Path $proj "logs\联盟复查.txt"
$fresh = (Test-Path $rep) -and ((Get-Item $rep).LastWriteTime -ge (Get-Date).Date)
if (-not $fresh) {
    "[$(Get-Date -Format 'yyyy-MM-dd HH:mm')] WARN 本轮无头会话未更新 logs\联盟复查.txt（文件仍为上一日），本轮结果只在 logs\联盟复查_raw.txt，需人工补查" | Add-Content $log -Encoding UTF8
}

"[$(Get-Date -Format 'yyyy-MM-dd HH:mm')] END exit=$rc  (报告正文见 logs\联盟复查.txt，原始输出见 logs\联盟复查_raw.txt)" | Add-Content $log -Encoding UTF8
