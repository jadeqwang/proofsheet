"""Gather free-licence hand photo thumbnails from Openverse + Wikimedia Commons.
Usage: python -I gather.py OUTDIR ["query one|query two|..."]   (extra arg replaces the default queries)
Writes OUTDIR/meta.jsonl and OUTDIR/<id>.jpg thumbnails."""
import sys, json, os, time, hashlib, urllib.parse, urllib.request

OUT = sys.argv[1]
EXTRA = sys.argv[2].split("|") if len(sys.argv) > 2 else None
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "hard-shots-handsearch/0.1 (reference-photo research script)"}
QUERIES = ["open palm", "hand palm up", "relaxed hand palm", "outstretched hand",
           "open hand", "palm of hand", "man hand palm", "empty palm", "hand reaching out palm"]
if EXTRA: QUERIES = EXTRA
OK_LIC = {"cc0", "pdm", "by", "by-sa"}

def get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

meta = {}
mpath = os.path.join(OUT, "meta.jsonl")
if os.path.exists(mpath):
    for l in open(mpath):
        d = json.loads(l); meta[d["id"]] = d

def add(d):
    if d["id"] in meta: return
    fn = os.path.join(OUT, d["id"] + ".jpg")
    try:
        b = get(d["thumb"])
        if len(b) < 2000: return
        open(fn, "wb").write(b); time.sleep(0.3 if d["src"] != "wikimedia" else 1.2)
    except Exception as e:
        print("thumb fail", d["id"], e); return
    meta[d["id"]] = d
    with open(mpath, "a") as f: f.write(json.dumps(d) + "\n")

# Openverse
for q in QUERIES:
    for page in (1, 2):
        u = "https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(
            {"q": q, "license": ",".join(sorted(OK_LIC)), "page_size": 20, "page": page,
             "category": "photograph", "mature": "false"})
        try:
            res = json.loads(get(u))["results"]
        except Exception as e:
            print("openverse fail", q, page, e); time.sleep(3); continue
        for r in res:
            if r.get("license") not in OK_LIC: continue
            add({"id": "ov_" + r["id"][:12], "src": "openverse/" + (r.get("source") or ""),
                 "title": r.get("title"), "page": r.get("foreign_landing_url"),
                 "url": r.get("url"), "thumb": r.get("thumbnail") or r.get("url"),
                 "license": r.get("license"), "license_version": r.get("license_version"),
                 "license_url": r.get("license_url"), "creator": r.get("creator"),
                 "attribution": r.get("attribution"), "query": q})
        print("openverse", q, page, len(meta)); time.sleep(1.5)

# Wikimedia Commons
for q in QUERIES[:6]:
    u = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": q + " filetype:bitmap", "gsrlimit": 30, "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": 400})
    try:
        pages = json.loads(get(u)).get("query", {}).get("pages", {})
    except Exception as e:
        print("commons fail", q, e); continue
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]; em = ii.get("extmetadata", {})
        lic = (em.get("LicenseShortName", {}).get("value") or "").lower()
        if "nc" in lic.split("-") or "nd" in lic.split("-"): continue
        if lic.startswith("cc0") or "public domain" in lic: L = "cc0/pd"
        elif lic.startswith("cc by-sa") or lic.startswith("cc-by-sa"): L = "by-sa"
        elif lic.startswith("cc by") or lic.startswith("cc-by"): L = "by"
        else: continue
        pid = "wc_" + hashlib.md5(p["title"].encode()).hexdigest()[:10]
        add({"id": pid, "src": "wikimedia", "title": p["title"],
             "page": ii.get("descriptionurl"), "url": ii.get("url"), "thumb": ii.get("thumburl"),
             "license": L, "license_version": em.get("LicenseShortName", {}).get("value"),
             "license_url": em.get("LicenseUrl", {}).get("value"),
             "creator": em.get("Artist", {}).get("value"), "attribution": None, "query": q})
    print("commons", q, len(meta)); time.sleep(4)
print("total", len(meta))
