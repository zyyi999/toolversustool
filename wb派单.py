# -*- coding: utf-8 -*-
r"""WorkBuddy 派单：写任务进 inbox，轮询 outbox 拿结果。
用法(--wait 必须用等号形式, 空格分隔会被当成输入文件):
  C:\Anaconda3\python.exe wb派单.py <任务ID> <任务说明文件> [输入文件] [--wait=N, 默认900]
任务说明文件/输入文件都是 UTF-8 文本。结果打印到 stdout，也存到 outbox/<ID>.result.md（WorkBuddy 写的）。"""
import sys, time
from pathlib import Path

BASE = Path(__file__).resolve().parent / "工作区" / "wb投递"
INBOX, OUTBOX = BASE / "inbox", BASE / "outbox"

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    wait = 900
    for a in sys.argv[1:]:
        if a.startswith("--wait"):
            wait = int(a.split("=", 1)[1]) if "=" in a else wait
    tid, instr_file = args[0], args[1]
    body = Path(instr_file).read_text(encoding="utf-8").strip()
    task = "# 任务 %s\n\n## 要做什么\n%s\n\n## 输出要求\n结果写入 outbox 目录，文件名：%s.result.md，UTF-8。\n" % (tid, body, tid)
    if len(args) > 2:
        task += "\n## 输入\n" + Path(args[2]).read_text(encoding="utf-8").strip() + "\n"
    (INBOX / (tid + ".md")).write_text(task, encoding="utf-8")
    print("[派单] %s 已投递，等待 WorkBuddy 处理（最长 %d 秒）..." % (tid, wait), flush=True)
    result = OUTBOX / (tid + ".result.md")
    t0 = time.time()
    while time.time() - t0 < wait:
        if result.exists():
            time.sleep(1)  # 等写入落稳
            print("[结果] " + "-" * 40)
            print(result.read_text(encoding="utf-8"))
            return 0
        time.sleep(5)
    print("[超时] %d 秒内未收到结果。检查 WorkBuddy 定时任务是否在跑。" % wait)
    return 1

sys.exit(main())
