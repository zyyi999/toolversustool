# -*- coding: utf-8 -*-
import io, yaml
d = yaml.safe_load(io.open(r"data\products.yaml", encoding="utf-8").read())
for p in d["products"]:
    if p["id"] in ("murf", "elevenlabs"):
        print(p["id"], "| url =", p.get("affiliate_url"))
        print("   applied_at =", p.get("applied_at"))
print("总产品数:", len(d["products"]))
