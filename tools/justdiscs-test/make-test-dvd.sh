#!/usr/bin/env bash
# make-test-dvd.sh: author a small, self-made PAL DVD-Video ISO with a real menu,
# for testing DVD-menu playback (Kodi tvOS M1). No commercial content involved.
#
# Result: a 3-button menu (Play / Chapter 2 / Title 2), Title 1 with 3 chapters,
# Title 2 with 1 chapter; both titles return to the menu when they end.
#
# Needs: ffmpeg, dvdauthor (+spumux), python3, and mkisofs/genisoimage (or
# hdiutil, built into macOS).
#   Ubuntu: sudo apt install ffmpeg dvdauthor genisoimage
#   macOS:  brew install ffmpeg dvdauthor
# Usage:   ./make-test-dvd.sh [output.iso]   (default: DiscRevival-Test.iso)
set -euo pipefail
mkdir -p "$(dirname "${1:-DiscRevival-Test.iso}")"
OUT="$(cd "$(dirname "${1:-DiscRevival-Test.iso}")" && pwd)/$(basename "${1:-DiscRevival-Test.iso}")"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
cd "$WORK"
export VIDEO_FORMAT=PAL

# drawtext needs an ffmpeg built with libfreetype; fall back to plain patterns.
txt() { if ffmpeg -hide_banner -filters 2>/dev/null | grep -q ' drawtext '; then
          echo ",drawtext=text='$1':fontsize=48:fontcolor=white:box=1:boxcolor=black@0.6:x=(w-tw)/2:y=h-120"; fi; }

clip() { # name, lavfi source, label, seconds
  ffmpeg -hide_banner -loglevel error -y -f lavfi -i "$2,scale=720:576,setsar=16/15$(txt "$3")" \
    -f lavfi -i "sine=frequency=440:sample_rate=48000" -t "$4" -aspect 4:3 -target pal-dvd "$1"; }

clip c1.mpg "testsrc2=size=720x576:rate=25"            "Title 1 - Chapter 1" 10
clip c2.mpg "smptebars=size=720x576:rate=25"           "Title 1 - Chapter 2" 10
clip c3.mpg "rgbtestsrc=size=720x576:rate=25"          "Title 1 - Chapter 3" 10
clip t2.mpg "mandelbrot=size=720x576:rate=25"          "Title 2"             10
printf "file '%s'\n" c1.mpg c2.mpg c3.mpg > list.txt
ffmpeg -hide_banner -loglevel error -y -f concat -safe 0 -i list.txt -aspect 4:3 -target pal-dvd t1.mpg

# Menu background: three labelled boxes (button areas match spumux below).
BOX="drawbox=x=200:y=150:w=320:h=70:color=white@0.9:t=4,drawbox=x=200:y=260:w=320:h=70:color=white@0.9:t=4,drawbox=x=200:y=370:w=320:h=70:color=white@0.9:t=4"
LBL=""
if ffmpeg -hide_banner -filters 2>/dev/null | grep -q ' drawtext '; then
  for b in "Play:175" "Chapter 2:285" "Title 2:395"; do
    LBL="$LBL,drawtext=text='${b%%:*}':fontsize=40:fontcolor=white:x=(w-tw)/2:y=${b##*:}"; done
  LBL="$LBL,drawtext=text='DiscRevival test disc':fontsize=44:fontcolor=yellow:x=(w-tw)/2:y=60"
fi
ffmpeg -hide_banner -loglevel error -y -f lavfi -i "color=c=navy:size=720x576:rate=25,setsar=16/15,$BOX$LBL" \
  -f lavfi -i "anullsrc=r=48000:cl=stereo" -t 2 -aspect 4:3 -target pal-dvd menu_bg.mpg

# Highlight/select overlays: 2-colour paletted PNGs with transparency (spumux needs <=4 colours).
python3 -I - <<'PY'
import struct, zlib
W, H = 720, 576
BOXES = [(200,150,320,70), (200,260,320,70), (200,370,320,70)]
def png(name, rgb):
    rows = []
    for y in range(H):
        row = bytearray(W)
        for (bx,by,bw,bh) in BOXES:
            if by <= y < by+bh:
                edge = y < by+6 or y >= by+bh-6
                for x in range(bx, bx+bw):
                    if edge or x < bx+6 or x >= bx+bw-6: row[x] = 1
        rows.append(b"\0" + bytes(row))
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 3, 0, 0, 0))
    data += chunk(b"PLTE", bytes([0,0,0]) + bytes(rgb)) + chunk(b"tRNS", bytes([0, 255]))
    data += chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")
    open(name, "wb").write(data)
png("highlight.png", (255,200,0))
png("select.png", (255,0,0))
PY

cat > spumux.xml <<'XML'
<subpictures><stream>
  <spu start="00:00:00.00" force="yes" highlight="highlight.png" select="select.png">
    <button name="b1" x0="200" y0="150" x1="520" y1="220" down="b2" up="b3"/>
    <button name="b2" x0="200" y0="260" x1="520" y1="330" up="b1" down="b3"/>
    <button name="b3" x0="200" y0="370" x1="520" y1="440" up="b2" down="b1"/>
  </spu>
</stream></subpictures>
XML
spumux -m dvd spumux.xml < menu_bg.mpg > menu.mpg 2>spumux.log || { cat spumux.log; exit 1; }

# Menu lives in titleset 1 (VMGM menus can't jump to chapters). First-play -> menu.
cat > dvd.xml <<'XML'
<dvdauthor dest="DVD">
  <vmgm>
    <fpc>jump titleset 1 menu;</fpc>
  </vmgm>
  <titleset>
    <menus>
      <pgc entry="root">
        <button name="b1">jump title 1;</button>
        <button name="b2">jump title 1 chapter 2;</button>
        <button name="b3">jump title 2;</button>
        <vob file="menu.mpg" pause="inf"/>
      </pgc>
    </menus>
    <titles>
      <pgc><vob file="t1.mpg" chapters="0,0:10,0:20"/><post>call menu;</post></pgc>
      <pgc><vob file="t2.mpg"/><post>call menu;</post></pgc>
    </titles>
  </titleset>
</dvdauthor>
XML
dvdauthor -x dvd.xml >dvdauthor.log 2>&1 || { cat dvdauthor.log; exit 1; }
if grep -q '^ERR' dvdauthor.log; then cat dvdauthor.log; exit 1; fi

# UDF+ISO9660 bridge with DVD-Video file ordering (libdvdread reads UDF).
MKISO="$(command -v mkisofs || command -v genisoimage || true)"
if [ -n "$MKISO" ]; then
  "$MKISO" -dvd-video -udf -V DISCREVIVAL_TEST -o "$OUT" DVD >mkisofs.log 2>&1 || { cat mkisofs.log; exit 1; }
elif command -v hdiutil >/dev/null; then
  # macOS built-in: UDF 1.02 + ISO9660 hybrid, which is what DVD-Video uses
  rm -f "$OUT"
  hdiutil makehybrid -quiet -udf -udf-version 1.02 -iso -default-volume-name DISCREVIVAL_TEST -o "$OUT" DVD \
    || exit 1
else
  echo "need mkisofs/genisoimage, or hdiutil on macOS"; exit 1
fi
echo "Wrote $OUT ($(du -h "$OUT" | cut -f1))"
