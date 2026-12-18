#!/usr/bin/env python3
"""Add cards queued in work/decisions/Z_CARDS_PENDING.jsonl to media/decisions.html's open list (r5 owner only).
Skips ids already on the page (open or named in SKIP = answered). Prints each card's vids/imgs path check."""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_SKIPF = os.path.join(ROOT, "work/decisions/answered_ids.txt")   # one answered card id per line (optional)
SKIP = set(sys.argv[1:]) | (set(x.strip() for x in open(_SKIPF) if x.strip()) if os.path.exists(_SKIPF) else set())
p = os.path.join(ROOT, "media/decisions.html")
L = open(p).read().split("\n")
i = [k for k, l in enumerate(L) if l.startswith("let D = [")][0]
txt = "\n".join(L)
new = []
for l in open(os.path.join(ROOT, "work/decisions/Z_CARDS_PENDING.jsonl")):
    if not l.strip():
        continue
    c = json.loads(l)
    if c["id"] in SKIP or ('"id": "%s"' % c["id"]) in txt:
        continue
    for k in ("sec", "id", "title", "ctx", "opts"):
        assert k in c, (c.get("id"), k)
    for src, cap in c.get("vids", []) + c.get("imgs", []):
        print(c["id"], "OK" if os.path.exists(os.path.join(ROOT, "media", src)) else "MISSING", src)
    new.append(c)
L[i + 1:i + 1] = [" " + json.dumps(c, ensure_ascii=False) + "," for c in new]
open(p, "w").write("\n".join(L))
print("added", [c["id"] for c in new])
