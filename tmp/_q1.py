import yaml, io, sys
sys.stdout.reconfigure(encoding="utf-8")
d = yaml.safe_load(io.open("data/products.yaml", encoding="utf-8"))
prods = d.get("products") or d
aff = 0
tot = 0
for p in (prods if isinstance(prods, list) else []):
    tot += 1
    a = p.get("affiliate") or {}
    url = p.get("affiliate_url")
    vs = p.get("verify_status")
    ap = str(p.get("applied_at") or "")[:34]
    print(f"{p.get('id'):<14} | aff={'Y' if url else '-'} | verify={vs} | applied={ap}")
    if url: aff += 1
print(f"TOTAL products={tot} affiliate_url_filled={aff}")
