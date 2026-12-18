#!/bin/bash
# build_page_media.sh FILM.mp4 : cut the six parts and the card stills for the phase-2 review page into review/page2/
set -e
cd "${PROJ:-$PWD}"   # project dir (or set PROJ=)
FF="${FFMPEG:-ffmpeg}"; SRC=$1; OUT=review/page2; FR=work/engine/render/out/frames_pub_540
mkdir -p $OUT/clips $OUT/img
B=(0 32.23 75.08 120.96 159.51 187.32 215.19)
for i in 0 1 2 3 4 5; do
  a=${B[$i]}; b=${B[$((i+1))]}
  $FF -v error -y -ss $a -to $b -i "$SRC" -c:v libx264 -preset slow -crf 22 -pix_fmt yuv420p -movflags +faststart -c:a aac -b:a 128k $OUT/clips/part_$((i+1)).mp4
done
still() { cp $FR/f_$(printf %06d $(python3 -c "print(round($1*24))")).jpg $OUT/img/$2.jpg; }
still 14.4 dock; still 24.4 s14; still 54.4 s34; still 56.4 wall; still 89.7 s46; still 197.2 s83; still 113.6 scroll61; still 111.6 scroll61b
still 192.6 scroll82; still 195.6 gate; still 47.6 tea; still 66.6 museum; still 79.2 fence; still 88.4 glass; still 98.2 mcc49; still 103.8 mcc51
still 146.9 vig; still 157.2 call; still 163.6 split; still 158.9 window; still 201.5 cup; still 100.3 mcc50; still 189.4 mcc81
ls -la $OUT/clips | awk '{print $5, $9}'
