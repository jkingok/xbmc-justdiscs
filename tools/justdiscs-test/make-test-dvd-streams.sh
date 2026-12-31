#!/usr/bin/env bash
# make-test-dvd-streams.sh: author a small, self-made NTSC DVD-Video ISO that
# exercises the DVD audio and subpicture codecs. No commercial content involved.
#
# Result: no menu (first play jumps straight into title 1), one 60 s title with
#   audio 1 (en) AC-3 stereo, 440 Hz
#   audio 2 (fr) MPEG-1 Layer II stereo, 660 Hz
#   audio 3 (de) LPCM 48 kHz 16-bit stereo, 880 Hz
#   subpicture 1 (en) a yellow bar on screen from 2 s to 18 s
#
# Needs: ffmpeg (encoders mpeg2video, ac3, mp2, pcm_dvd), dvdauthor (+spumux),
# python3, and mkisofs/genisoimage or macOS hdiutil.
# Usage: ./make-test-dvd-streams.sh [output.iso]  (default: DiscRevival-Streams.iso)
set -euo pipefail
mkdir -p "$(dirname "${1:-DiscRevival-Streams.iso}")"
OUT="$(cd "$(dirname "${1:-DiscRevival-Streams.iso}")" && pwd)/$(basename "${1:-DiscRevival-Streams.iso}")"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
cd "$WORK"
export VIDEO_FORMAT=NTSC
SECS=60  # long enough for the audio switches after the subtitle check

# Video plus three audio tracks with different tones, so each is identifiable.
ffmpeg -hide_banner -loglevel error -y \
  -f lavfi -i "testsrc2=size=720x480:rate=30000/1001,setsar=8/9" \
  -f lavfi -i "sine=frequency=440:sample_rate=48000" \
  -f lavfi -i "sine=frequency=660:sample_rate=48000" \
  -f lavfi -i "sine=frequency=880:sample_rate=48000" \
  -map 0:v -map 1:a -map 2:a -map 3:a -t "$SECS" -target ntsc-dvd -aspect 4:3 \
  -c:a:0 ac3 -b:a:0 192k -ac:a:0 2 \
  -c:a:1 mp2 -b:a:1 192k -ac:a:1 2 \
  -c:a:2 pcm_dvd -ac:a:2 2 \
  title_raw.mpg

# ffmpeg numbers streams per type, so all three tracks come out as substream 0
# (AC-3 0x80, MPEG 0xC0, LPCM 0xA0) and players that map DVD audio track N to
# substream N see them as one stream. Renumber as an authored disc would have
# them: track 2 MPEG 0xC1, track 3 LPCM 0xA2.
python3 -I - title_raw.mpg title.mpg <<'PY'
import sys
d = bytearray(open(sys.argv[1], "rb").read())
i = 0
while i + 4 <= len(d):
    if d[i:i + 3] != b"\0\0\1":
        sys.exit("renumber: lost sync at %d" % i)
    sid = d[i + 3]
    if sid == 0xB9:  # program end
        break
    if sid == 0xBA:  # MPEG-2 pack header
        i += 14 + (d[i + 13] & 7)
        continue
    if sid == 0xC0:
        d[i + 3] = 0xC1
    elif sid == 0xBD:  # private stream 1: substream id is the first payload byte
        p = i + 9 + d[i + 8]
        if d[p] == 0xA0:
            d[p] = 0xA2
    i += 6 + ((d[i + 4] << 8) | d[i + 5])
open(sys.argv[2], "wb").write(d)
PY

# Subpicture: one 2-colour paletted PNG with a bar across the lower third.
python3 -I - <<'PY'
import struct, zlib
W, H = 720, 480
rows = []
for y in range(H):
    on = 380 <= y < 420
    rows.append(b"\0" + bytes([1 if on and 120 <= x < 600 else 0 for x in range(W)]))
def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 3, 0, 0, 0))
data += chunk(b"PLTE", bytes([0, 0, 0, 255, 255, 0])) + chunk(b"tRNS", bytes([0, 255]))
data += chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")
open("sub.png", "wb").write(data)
PY

cat > spumux.xml <<'XML'
<subpictures><stream>
  <spu start="00:00:02.00" end="00:00:18.00" image="sub.png"/>
</stream></subpictures>
XML
spumux -m dvd -s 0 spumux.xml < title.mpg > title_sub.mpg 2>spumux.log || { cat spumux.log; exit 1; }

cat > dvd.xml <<'XML'
<dvdauthor dest="DVD">
  <vmgm><fpc>jump title 1;</fpc></vmgm>
  <titleset>
    <titles>
      <video format="ntsc" aspect="4:3"/>
      <audio lang="en"/>
      <audio lang="fr"/>
      <audio lang="de"/>
      <subpicture lang="en"/>
      <pgc><vob file="title_sub.mpg" chapters="0,0:10"/></pgc>
    </titles>
  </titleset>
</dvdauthor>
XML
dvdauthor -x dvd.xml >dvdauthor.log 2>&1 || { cat dvdauthor.log; exit 1; }
if grep -q '^ERR' dvdauthor.log; then cat dvdauthor.log; exit 1; fi

MKISO="$(command -v mkisofs || command -v genisoimage || true)"
if [ -n "$MKISO" ]; then
  "$MKISO" -dvd-video -udf -V DISCREVIVAL_STREAMS -o "$OUT" DVD >mkisofs.log 2>&1 || { cat mkisofs.log; exit 1; }
elif command -v hdiutil >/dev/null; then
  rm -f "$OUT"
  hdiutil makehybrid -quiet -udf -udf-version 1.02 -iso -default-volume-name DISCREVIVAL_STREAMS -o "$OUT" DVD \
    || exit 1
else
  echo "need mkisofs/genisoimage, or hdiutil on macOS"; exit 1
fi
echo "Wrote $OUT ($(du -h "$OUT" | cut -f1))"
