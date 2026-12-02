# -*- coding: utf-8 -*-
r"""IndexNow 提交：把 sitemap.xml 里的全部 URL 推给 Bing/Yandex。
用法: C:\Anaconda3\python.exe IndexNow提交.py [--dry]
退出码: 0=提交成功(200/202) 1=失败。"""
import json
import re
import sys
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent
cfg_text = (ROOT / "config.yaml").read_text(encoding="utf-8")
key = re.search(r'indexnow_key:\s*"?([0-9a-f]{8,})"?', cfg_text).group(1)
domain = re.search(r'site_domain:\s*"?(https?://[^"\s]+)"?', cfg_text).group(1).rstrip("/")
host = domain.split("//", 1)[1]

sm = (ROOT / "site" / "sitemap.xml").read_text(encoding="utf-8")
urls = re.findall(r"<loc>(.*?)</loc>", sm)
if not urls:
    print("sitemap.xml 没有 URL，中止")
    sys.exit(1)

payload = {
    "host": host,
    "key": key,
    "keyLocation": "%s/%s.txt" % (domain, key),
    "urlList": urls,
}
print("host=%s urls=%d key=%s..." % (host, len(urls), key[:8]))
if "--dry" in sys.argv:
    print("\n".join(urls))
    sys.exit(0)

req = urllib.request.Request(
    "https://api.indexnow.org/indexnow",
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json; charset=utf-8",
             "User-Agent": "toolversustool-indexnow/1.0"},
    method="POST")
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        print("HTTP %d —— IndexNow 已接收" % r.status)
except urllib.error.HTTPError as e:
    body = e.read(200).decode("utf-8", "replace")
    print("HTTP %d %s" % (e.code, body))
    sys.exit(1 if e.code not in (200, 202) else 0)
except Exception as e:
    print("网络失败: %s %s" % (type(e).__name__, e))
    sys.exit(1)
