# -*- coding: utf-8 -*-
r"""检查选题源.py - 探测各选题数据源在本机的可达性。
新项目的内容选题依赖这些公开接口; 国内宿舍网络下部分不可用, 故先实测再决定架构。
用法: C:\Anaconda3\python.exe 检查选题源.py
"""
import json, time, urllib.request, urllib.error

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 CodexTT1/1.0"

SOURCES = [
    ("google-suggest", "https://suggestqueries.google.com/complete/search?client=firefox&q=ai+video"),
    ("bing-suggest",   "https://www.bing.com/osjson.aspx?query=ai+video+generator"),
    ("ddg-suggest",    "https://duckduckgo.com/ac/?q=ai+video+generator&type=list"),
    ("hn-algolia",     "https://hn.algolia.com/api/v1/search?query=video%20generator&hitsPerPage=3"),
    ("reddit-json",    "https://www.reddit.com/r/aivideo/about.json"),
    ("github-api",     "https://api.github.com/search/repositories?q=ai+video&sort=stars&per_page=3"),
    ("hf-api",         "https://huggingface.co/api/models?search=video&sort=downloads&limit=3"),
    ("producthunt",    "https://www.producthunt.com/topics/ai"),
]

def probe(name, url, timeout=10):
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(4000)
            ms = int((time.time() - t0) * 1000)
            ok = r.status == 200 and len(body) > 10
            return ("OK " if ok else "WARN", r.status, ms, body[:120].decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return ("FAIL", e.code, int((time.time() - t0) * 1000), str(e.reason))
    except Exception as e:
        return ("FAIL", "-", int((time.time() - t0) * 1000), type(e).__name__ + ": " + str(e)[:80])

print("%-14s %-5s %-7s %s" % ("SOURCE", "STAT", "CODE", "MS / DETAIL"))
print("-" * 78)
results = {}
for name, url in SOURCES:
    st, code, ms, detail = probe(name, url)
    results[name] = st
    print("%-14s %-5s %-7s %5dms  %s" % (name, st, code, ms, detail.replace("\n", " ")[:44]))

usable = [k for k, v in results.items() if v == "OK "]
print("\nusable sources: " + (", ".join(usable) if usable else "NONE"))
print("offline fallback required: " + ("YES" if len(usable) < 3 else "NO"))
