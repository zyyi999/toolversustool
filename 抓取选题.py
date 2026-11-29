# -*- coding: utf-8 -*-
r"""抓取选题.py —— 从实测可达的公开源挖英文长尾选题。

本机实测(见 检查选题源.py): google-suggest / ddg / reddit / hf 全部不可达,
只有 bing-suggest(309ms) / hn-algolia(2068ms) / github-api(777ms) 能用。
所以本地只跑这三个; Google 生态的数据留给 CI(海外节点)去抓, 见 .github\workflows\daily.yml。

重要: 本脚本只产出"候选清单", 不自动写进 data\topics.yaml。
      选题决定权保留给人/AI 审核 —— 这是那 5% 里最值钱的部分。
用法: C:\Anaconda3\python.exe 抓取选题.py
"""
import json, time, urllib.request, urllib.parse, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 CodexTT1/1.0"
SEEDS = ["ai video generator", "pixverse", "hailuo ai", "kling ai", "capcut ai",
         "reelshort", "dramabox", "ai video no watermark", "short drama app"]
# 有商业意图的信号词, 命中才值得写
BUY_SIGNALS = ["vs", "versus", "best", "compare", "alternative", "no watermark",
               "free", "pricing", "worth", "review", "for tiktok", "without paying"]


def get(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def bing_suggest(q):
    d = get("https://www.bing.com/osjson.aspx?query=" + urllib.parse.quote(q))
    return d[1] if isinstance(d, list) and len(d) > 1 else []


def google_suggest(q):
    """本机不可达(直连被墙+当前节点不放行), 但 GitHub Actions 海外 runner 可达。
    所以它排在 bing 前面: CI 里用它, 本机自动降级到 bing。"""
    d = get("https://suggestqueries.google.com/complete/search?client=firefox&q=" + urllib.parse.quote(q))
    return d[1] if isinstance(d, list) and len(d) > 1 else []


SUGGEST_SOURCES = [("google-suggest", google_suggest), ("bing-suggest", bing_suggest)]


def hn_recent(q, hours=24 * 30):
    out = []
    try:
        d = get("https://hn.algolia.com/api/v1/search_by_date?query=" + urllib.parse.quote(q) + "&hitsPerPage=8")
        cutoff = time.time() - hours * 3600
        for h in d.get("hits", []):
            ts = h.get("created_at", "")
            if ts and time.mktime(dt.datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S").timetuple()) > cutoff:
                out.append((h.get("title") or "", h.get("url") or ""))
    except Exception:
        pass
    return out


def pick_live_sources(sample):
    """本次运行只探测一次。google 在本机不可达, 逐词重试会白等 9 次超时(实测 42 秒)。
    CI 海外 runner 里 google 可用, 于是自动选它。"""
    live = []
    for name, fn in SUGGEST_SOURCES:
        try:
            words = fn(sample)
            if words:
                print("  选题源 %-14s 可用 (%d 个联想词)" % (name, len(words)))
                live.append((name, fn))
            else:
                print("  选题源 %-14s 返回空, 本次跳过" % name)
        except Exception as e:
            print("  选题源 %-14s 不可用(%s), 本次跳过" % (name, type(e).__name__))
    return live


def main():
    print("探测选题源可用性...")
    active = pick_live_sources(SEEDS[0])
    if not active:
        print("[!!] 没有任何选题源可用, 本次只更新近期信号")

    rows, seen = [], set()
    stats = {n: {"ok": 0, "fail": 0, "words": 0} for n, _ in SUGGEST_SOURCES}
    used = {}
    for seed in SEEDS:
        for sname, fn in (active or []):
            try:
                words = fn(seed)
            except Exception as e:
                stats[sname]["fail"] += 1
                continue
            if not words:
                stats[sname]["fail"] += 1
                continue
            stats[sname]["ok"] += 1
            stats[sname]["words"] += len(words)
            used[seed] = sname          # 记录这个种子词最终由哪个源供给
            for kw in words:
                k = (kw or "").strip().lower()
                if not k or k in seen:
                    continue
                seen.add(k)
                hit = [b for b in BUY_SIGNALS if b in k]
                if hit:
                    rows.append({"keyword": k, "source": sname,
                                 "intent": ",".join(hit), "seed": seed})
            break                        # 有一个源成功就够了, 不重复抓
        time.sleep(0.4)

    news = []
    for s in ["video generator", "short drama", "text to video"]:
        news += hn_recent(s)

    today = dt.date.today().isoformat()
    lines = ["# 选题候选 (自动生成于 %s, 不要手工编辑此文件)" % today,
             "# 人工/AI 审核后才写进 data\\topics.yaml", "", "candidates:"]
    for r in sorted(rows, key=lambda x: -len(x["intent"])):
        lines.append('  - keyword: "%s"' % r["keyword"])
        lines.append('    intent: "%s"' % r["intent"])
        lines.append('    source: %s' % r["source"])
    lines.append("")
    lines.append("recent_signals:  # Hacker News 近 30 天, 新工具=竞争少的窗口")
    for t, u in news[:25]:
        if t:
            lines.append('  - "%s"' % t.replace('"', "'"))
    (ROOT / "data" / "选题候选.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")

    src_line = ", ".join("%s 成功%d/失败%d 词%d" % (n, v["ok"], v["fail"], v["words"])
                         for n, v in stats.items())
    status = ("candidates=%d signals=%d | %s | 实际供源=%s"
              % (len(rows), len(news), src_line,
                 ",".join(sorted(set(used.values()))) or "无"))
    try:
        (ROOT / "logs" / "选题状态.txt").write_text(
            "%s\n%s\n" % (dt.datetime.now().isoformat(timespec="seconds"), status),
            encoding="utf-8")
    except Exception:
        pass

    print("抓取完成: %d 个含商业意图的候选词, %d 条近期信号" % (len(rows), len(news)))
    print("  供源统计:", src_line)
    print("  实际供源:", ",".join(sorted(set(used.values()))) or "无")
    if len(rows) == 0:
        print("\n[!!] 候选词为 0 -> 所有选题源在本次运行环境都不可用。")
        print("     站点仍会正常部署, 但选题不会更新。检查 workflow 里这一步的日志。")
    print("已写入 data\\选题候选.yaml  (未自动改动 topics.yaml)")
    for r in sorted(rows, key=lambda x: -len(x["intent"]))[:12]:
        print("   %-46s [%s]" % (r["keyword"], r["intent"]))


if __name__ == "__main__":
    main()
