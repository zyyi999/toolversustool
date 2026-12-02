import urllib.request, urllib.error, socket
PATHS = [
 "https://dash.partnerstack.com/home",
 "https://dash.partnerstack.com/murfai/messages",
 "https://dash.partnerstack.com/elevenlabsinc/messages",
 "https://dash.partnerstack.com/elevenlabsinc",
 "https://app.impact.com/secure/member/home/mview.ihtml",
]
H = {
 "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
 "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
 "Accept-Encoding": "gzip, deflate",
 "Accept-Language": "en-US,en;q=0.9",
}
socket.setdefaulttimeout(20)
for name, proxies in (("proxy", {"http":"http://127.0.0.1:7897","https":"http://127.0.0.1:7897"}), ("direct", None)):
    handlers = [urllib.request.ProxyHandler(proxies)] if proxies else []
    opener = urllib.request.build_opener(*handlers)
    for url in PATHS:
        try:
            with opener.open(urllib.request.Request(url, headers=H)) as r:
                print("[{}] {} {} final={}".format(name, r.status, url, r.url))
        except urllib.error.HTTPError as e:
            print("[{}] HTTP {} {} cf={}".format(name, e.code, url, e.headers.get("cf-mitigated")))
        except Exception as e:
            print("[{}] FAIL {} {} {}".format(name, type(e).__name__, e, url))
