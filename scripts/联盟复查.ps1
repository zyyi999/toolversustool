# TT-海外 联盟每日复查（由任务计划程序 11:15 触发，非常驻）
$ErrorActionPreference = "Continue"
$proj  = "C:\Users\矣\Desktop\TT1\海外联盟自动化"
$log   = Join-Path $proj "logs\联盟复查运行日志.txt"
$pfile = Join-Path $proj "scripts\联盟复查_prompt.txt"

# 守卫：桌面应用（模型网关 15721）没开着就跳过，不白跑
if (-not (Get-NetTCPConnection -LocalPort 15721 -State Listen -ErrorAction SilentlyContinue)) {
    "[$(Get-Date -Format 'yyyy-MM-dd HH:mm')] SKIPPED: Codex 应用未运行(15721 未监听)" | Add-Content $log -Encoding UTF8
    exit 0
}

"[$(Get-Date -Format 'yyyy-MM-dd HH:mm')] START" | Add-Content $log -Encoding UTF8
# prompt 走 stdin，避免多行参数被 cmd 包装层截断
$out = (Get-Content $pfile -Raw -Encoding UTF8) | codex exec --skip-git-repo-check --dangerously-bypass-approvals-and-sandbox --cd $proj - 2>&1 | Select-Object -Last 60
$rc = $LASTEXITCODE
$out | Add-Content $log -Encoding UTF8
"[$(Get-Date -Format 'yyyy-MM-dd HH:mm')] END exit=$rc" | Add-Content $log -Encoding UTF8