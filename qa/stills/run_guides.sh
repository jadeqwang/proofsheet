#!/bin/bash
# Run guidecheck.py for every set's guides (one Blender at a time, nice, 4 threads).
# usage: run_guides.sh SETS_DIR OUT_DIR [guide_stem ...]   (default stems: every X.png that has an X_charcoal*.png)
SETS=${1:-/home/jade/Documents/industrial/brief/sets}; OUT=${2:-/home/jade/Documents/industrial/brief/qa/stills/_guide}
BL=${BLENDER:-/home/jade/opt/blender-4.5.17-linux-x64/blender}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT"
for d in "$SETS"/*/out; do
  s=$(basename "$(dirname "$d")")
  for g in $(ls "$d" | grep -E '_charcoal.*\.png$' | sed -E 's/_charcoal.*//' | sort -u); do
    [ -f "$d/$g.png" ] || continue
    o="$OUT/${s}__$g.json"; [ -s "$o" ] && [ -z "$FORCE" ] && continue
    # the blend whose scenes hold the guide's camera: set.blend unless another .blend names the scene
    sc=$(python3 -c "
import struct,sys
d=open('$d/$g.png','rb').read();p=8;m={}
while p<len(d):
  n,t=struct.unpack('>I4s',d[p:p+8]);b=d[p+8:p+8+n]
  if t==b'tEXt': k,v=b.split(b'\0',1);m[k.decode()]=v.decode('latin-1').encode('latin-1').decode('utf-8','replace')
  if t==b'IEND':break
  p+=12+n
print(m.get('Scene',''))")
    echo "== $s $g (scene '$sc')"
    for blend in "$d/set.blend" $(ls "$d"/*.blend | grep -v '/set.blend$'); do
      while [ "$(pgrep -c -f 'qa/stills/guidecheck.py')" -ge 2 ]; do sleep 20; done   # at most 2 of our own
      rm -f "$o"; nice "$BL" -b "$blend" -t 4 --python-exit-code 9 --python "$HERE/guidecheck.py" -- --guide "$d/$g.png" --out "$o" > "$o.log" 2>&1
      rc=$?; grep -E "guidecheck|Error|Traceback" "$o.log" | tail -3
      [ $rc -eq 0 ] && [ -s "$o" ] && break
    done
  done
done
