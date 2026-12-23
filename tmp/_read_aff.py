import yaml, io, os
os.chdir(r"C:\Users\矣\Desktop\TT1\海外联盟自动化")
d = yaml.safe_load(io.open("data/products.yaml", encoding="utf-8"))
items = d.get("products") or d
if isinstance(items, dict):
    items = list(items.values())
n_url = 0
for p in items:
    if not isinstance(p, dict):
        continue
    name = p.get("name")
    au = p.get("affiliate_url")
    ap = p.get("applied_at")
    vs = p.get("verify_status")
    has = bool(au and str(au).strip())
    n_url += 1 if has else 0
    print("---", name)
    print("  affiliate_url:", (str(au)[:120] if has else "(empty)"))
    print("  applied_at(head):", (str(ap)[:90] if ap else "(none)"))
    print("  verify_status:", vs)
print("TOTAL products:", len(items), " with affiliate_url:", n_url)
