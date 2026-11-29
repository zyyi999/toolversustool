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


def main():
    rows, seen = [], set()
    for s in SEEDS:
        try:
            for kw in bing_suggest(s):
                k = (kw or "").strip().lower()
                if not k or k in seen:
                    continue
                seen.add(k)
                hit = [b for b in BUY_SIGNALS if b in k]
                if hit:
                    rows.append({"keyword": k, "source": "bing-suggest",
                                 "intent": ",".join(hit), "seed": s})
        except Exception as e:
            print("  [!] bing 失败 %s: %s" % (s, type(e).__name__))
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

    print("抓取完成: %d 个含商业意图的候选词, %d 条近期信号" % (len(rows), len(news)))
    print("已写入 data\\选题候选.yaml  (未自动改动 topics.yaml)")
    for r in sorted(rows, key=lambda x: -len(x["intent"]))[:12]:
        print("   %-46s [%s]" % (r["keyword"], r["intent"]))


if __name__ == "__main__":
    main()
