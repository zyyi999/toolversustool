# -*- coding: utf-8 -*-
"""线上核对: Murf 追踪链接是否已经出现在 toolversustool.com。不走代理。"""
import io, re, urllib.request, ssl
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/143.0.0.0 Safari/537.36",
     "Accept": "text/html,*/*", "Accept-Encoding": "identity"}
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
for path in ["/murf-vs-elevenlabs/", "/descript-vs-murf-vs-speechify/", "/speechify-vs-elevenlabs-vs-murf/"]:
    url = "https://toolversustool.com" + path
    try:
        with opener.open(urllib.request.Request(url, headers=H), timeout=20) as r:
            body = io.read if False else r.read().decode("utf-8", "replace")
            n = body.count("get.murf.ai/9py8hi1r0y6e")
            note = "Editorial note" in body
            print("%-38s HTTP %s  追踪链接命中=%d  EditorialNote=%s" % (path, r.status, n, note))
    except Exception as e:
        print("%-38s FAIL %s: %s" % (path, type(e).__name__, e))
