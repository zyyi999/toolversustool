# -*- coding: utf-8 -*-
import re, pathlib, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}
OUT = pathlib.Path(r"C:\Users\矣\Desktop\TT1\海外联盟自动化\设计稿\assets\fonts")
OUT.mkdir(parents=True, exist_ok=True)
URL = ("https://fonts.googleapis.com/css2?family=Archivo:wght@600;700"
       "&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&display=swap")
css = urllib.request.urlopen(urllib.request.Request(URL, headers=UA), timeout=60).read().decode("utf-8")
blocks = re.findall(r"/\* ([a-z-]+) \*/\s*@font-face\s*\{([^}]*)\}", css)
print("blocks:", len(blocks), sorted(set(s for s, _ in blocks)))
keep = []
for subset, body in blocks:
    if subset != "latin":
        continue
    m_f = re.search(r"font-family:\s*\x27([^\x27]+)\x27", body)
    m_s = re.search(r"font-style:\s*([a-z]+)", body)
    m_w = re.search(r"font-weight:\s*(\d+)", body)
    m_u = re.search(r"url\((https://[^)]+\.woff2)\)", body)
    if not (m_f and m_s and m_w and m_u):
        print("SKIP parse fail"); continue
    fam, sty, wgt, src = m_f.group(1), m_s.group(1), m_w.group(1), m_u.group(1)
    fname = "%s-%s-%s.woff2" % (fam.replace(" ", ""), wgt, sty)
    data = urllib.request.urlopen(urllib.request.Request(src, headers=UA), timeout=60).read()
    (OUT / fname).write_bytes(data)
    keep.append("@font-face{font-family:\x27%s\x27;font-style:%s;font-weight:%s;font-display:swap;src:url(\x27fonts/%s\x27) format(\x27woff2\x27);}" % (fam, sty, wgt, fname))
    print("ok", fname, len(data))
(OUT.parent / "fonts.css").write_text("\n".join(keep) + "\n", encoding="utf-8")
print("faces:", len(keep))
