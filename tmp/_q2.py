import hashlib, urllib.request, sys
sys.stdout.reconfigure(encoding="utf-8")
raw = urllib.request.urlopen("https://toolversustool.com/sitemap.xml", timeout=25).read()
loc = "C:/Users/矣/Desktop/TT1/海外联盟自动化/site/sitemap.xml"
loc_b = open(loc, "rb").read()
print("online bytes", len(raw), "local bytes", len(loc_b))
print("identical:", raw == loc_b)
on = [l.strip() for l in raw.decode("utf-8").splitlines() if l.strip()]
lo = [l.strip() for l in loc_b.decode("utf-8").splitlines() if l.strip()]
print("online lines", len(on), "local lines", len(lo))
diff = [ (a,b) for a,b in zip(on,lo) if a!=b ]
print("diff_count", len(diff))
for a,b in diff[:6]:
    print("ON:", a[:120]); print("LO:", b[:120])
print("online sha", hashlib.sha256(raw).hexdigest())
