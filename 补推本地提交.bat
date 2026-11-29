@echo off
cd /d "%~dp0"
set GIT=C:\codex\Git\cmd\git.exe

echo [1/4] fetch ...
"%GIT%" fetch origin
if errorlevel 1 goto :failfetch

echo [2/4] rebase ...
"%GIT%" rebase origin/main
if errorlevel 1 goto :conflict

echo [3/4] rebuild ...
C:\Anaconda3\python.exe Éú³ÉÕ¾µã.py
"%GIT%" add -A
"%GIT%" diff --cached --quiet || "%GIT%" commit -m "build: rebuild after rebase"

echo [4/4] push ...
"%GIT%" push origin main
if errorlevel 1 goto :failpush

echo.
echo OK  done. Cloudflare will redeploy automatically.
pause
exit /b 0

:failfetch
echo.
echo FAIL fetch - github.com not reachable right now.
echo        Switch Clash node, or run this file again later.
echo        Your local commit is safe, nothing is lost.
pause
exit /b 1

:conflict
echo.
echo CONFLICT during rebase. Conflicted files:
"%GIT%" diff --name-only --diff-filter=U
echo.
echo Do NOT edit by hand. Screenshot this window and ask the agent.
echo To give up this rebase:  git rebase --abort
pause
exit /b 2

:failpush
echo.
echo FAIL push - network issue. Run this file again later.
pause
exit /b 3