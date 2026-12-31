# -*- coding: utf-8 -*-
import io, sys, hashlib
sys.stdout.reconfigure(encoding="utf-8")
p = "logs/联盟复查.txt"
raw = io.open(p, "rb").read()
t = raw.decode("utf-8-sig")
L = [x for x in t.replace("\r\n", "\n").split("\n") if x.strip()]
print("bytes=", len(raw), "has_BOM=", raw[:3] == b"\xef\xbb\xbf", "CRLF=", raw.count(b"\r\n"))
print("lines=", len(L))
for i, x in enumerate(L, 1):
    print(f"[{i}] {x[:78]}")
print("sha256=", hashlib.sha256(raw).hexdigest()[:16])
