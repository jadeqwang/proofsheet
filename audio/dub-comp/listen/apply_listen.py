#!/usr/bin/env python3
"""apply_listen.py <decisions_in.json> <astra/listen.json> <decisions_out.json> [--keep L11b,V1a ...]
Replace numeric picks with the listening model's per-unit picks. Units listed in --keep, reference/none units
and units the listener did not pick a take for are left alone. Prints the changes. Then re-render with
`dubcomp.py <config> comp --decisions <out> --out comp_vN`, read the join list, and give both sides of any
take-to-take "legato handoff" to one take (use the listener's 2nd choice / its section-flow note)."""
import json, sys
a = sys.argv[1:]; keep = set()
if '--keep' in a: i = a.index('--keep'); keep = set(a[i + 1].split(',')); a = a[:i]
d = json.load(open(a[0])); L = json.load(open(a[1]))['units']
for u, v in L.items():
    p = v.get('pick'); cur = d['units'].get(u)
    if u in keep or not cur or 'take' not in cur or p in (None, 'REF', cur['take']): continue
    print(f"{u}: {cur['take']} -> {p}  ({v.get('grade')})"); cur['take'] = p
json.dump(d, open(a[2], 'w'), indent=1)
