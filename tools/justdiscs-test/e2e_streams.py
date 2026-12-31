#!/usr/bin/env python3
"""DVD audio/subpicture codec test for JustDiscs in the tvOS simulator.

Plays a self-authored ISO (make-test-dvd-streams.sh) over HTTP and checks that
VideoPlayer sees the three DVD audio formats (AC-3, MPEG audio, LPCM) and the
subpicture stream, can switch to each audio stream and keep playing, and can
show the subtitle. Complements e2e_sim.py (menus, chapters, seeking), and
guards FFmpeg trimming (JUSTDISCS_DVD_FFMPEG), since a missing decoder shows
up here as a stalled or failed stream.

Usage:
  e2e_streams.py --app PATH/JustDiscs.app [--device NAME] [--iso DiscRevival-Streams.iso]
                 [--out results-DIR] [--keep-running]
"""
import argparse
import os
import struct
import subprocess
import zlib
import plistlib
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import range_server  # noqa: E402
from e2e_sim import KodiRPC, Run, finish, secs, set_http_password, sh, stop, wait_for  # noqa: E402

AUDIO = 3  # streams on the test disc: en AC-3, fr MP2, de LPCM


def props(rpc, *names):
    return rpc.props(*names) or {}


def playing_time(rpc):
    t = props(rpc, "time").get("time")
    return secs(t) if t else None


def advancing(rpc, gap=1.5):
    t1 = playing_time(rpc)
    time.sleep(gap)
    t2 = playing_time(rpc)
    return t1 is not None and t2 is not None and t2 > t1, t1, t2


def png_pixels(path, width=192):
    """Downscale a screenshot with sips and decode it: (w, h, rows of RGB tuples)."""
    small = path + ".small.png"
    subprocess.run(["sips", "-Z", str(width), path, "--out", small], capture_output=True, check=True)
    data = open(small, "rb").read()
    pos, idat = 8, b""
    w = h = 0
    while pos < len(data):
        n, t = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + n]
        if t == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", chunk[:10])
            if depth != 8 or ctype not in (2, 6):
                raise ValueError("unexpected PNG format")
            bpp = 3 if ctype == 2 else 4
        elif t == b"IDAT":
            idat += chunk
        pos += 12 + n
    raw, stride = zlib.decompress(idat), w * bpp
    rows, prev = [], bytearray(stride)
    for y in range(h):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b, c = prev[x], prev[x - bpp] if x >= bpp else 0
            if f == 1: line[x] = (line[x] + a) & 255
            elif f == 2: line[x] = (line[x] + b) & 255
            elif f == 3: line[x] = (line[x] + (a + b) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append([tuple(line[i:i + 3]) for i in range(0, stride, bpp)])
        prev = line
    os.remove(small)
    return w, h, rows


def subtitle_bar_share(path):
    """Share of yellow pixels where the test subtitle bar sits (x 120-600, y 380-420
    of the 720x480 frame, which the 16:9 screen pillarboxes to 4:3)."""
    w, h, rows = png_pixels(path)
    fw = h * 4 / 3
    x0 = (w - fw) / 2
    xs = range(int(x0 + fw * 130 / 720), int(x0 + fw * 590 / 720))
    ys = range(int(h * 386 / 480), int(h * 414 / 480))
    px = [rows[y][x] for y in ys for x in xs]
    yellow = sum(1 for r, g, b in px if r > 180 and g > 180 and b < 100)
    return round(yellow / max(1, len(px)), 2)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", required=True)
    ap.add_argument("--device")
    ap.add_argument("--iso", default=os.path.join(HERE, "DiscRevival-Streams.iso"))
    ap.add_argument("--port", type=int, default=8001)
    ap.add_argument("--out", default=os.path.join(os.getcwd(), time.strftime("results-streams-%Y%m%d-%H%M%S")))
    ap.add_argument("--keep-running", action="store_true")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    run = Run(a.out)
    started = time.time()

    if not os.path.exists(a.iso):
        print(f"Building test ISO {a.iso}", flush=True)
        sh(os.path.join(HERE, "make-test-dvd-streams.sh"), a.iso, capture=False)

    http_log = os.path.join(a.out, "http.jsonl")
    srv = range_server.make_server(os.path.dirname(os.path.abspath(a.iso)), a.port, http_log, "127.0.0.1")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{a.port}/{os.path.basename(a.iso)}"

    with open(os.path.join(a.app, "Info.plist"), "rb") as f:
        bundle_id = plistlib.load(f)["CFBundleIdentifier"]

    if "Booted" not in sh("xcrun", "simctl", "list", "devices", "booted"):
        if not a.device:
            sys.exit("No simulator booted; pass --device")
        sh("xcrun", "simctl", "boot", a.device)
    sh("xcrun", "simctl", "bootstatus", "booted", "-b")
    sh("xcrun", "simctl", "terminate", "booted", bundle_id, check=False)
    sh("xcrun", "simctl", "install", "booted", a.app)
    sh("xcrun", "simctl", "launch", "booted", bundle_id)

    rpc = KodiRPC()
    if not run.check("launch: JSON-RPC answers on 127.0.0.1:9090", rpc.connect(180)):
        return finish(run, a, bundle_id, started)
    time.sleep(5)
    set_http_password(rpc)

    rpc.call("Player.Open", {"item": {"file": url}, "options": {"resume": False}})
    # A DVD sends each subpicture once, when it starts (here at 2 s), and the
    # player keeps only what it has received, so turn subtitles on before then.
    pid = wait_for(rpc.player_id, 10, step=0.1)
    sub_err = None
    try:
        rpc.call("Player.SetSubtitle", {"playerid": pid, "subtitle": 0, "enable": True})
    except RuntimeError as e:
        sub_err = str(e)
    started_play = wait_for(lambda: (playing_time(rpc) or 0) > 0.5, 30)
    ok, t1, t2 = advancing(rpc)
    run.check("open: title 1 plays straight from first-play", started_play and ok, t1=t1, t2=t2)

    p = props(rpc, "audiostreams", "currentaudiostream", "subtitles")
    subs = p.get("subtitles") or []
    wait_for(lambda: 4 < (playing_time(rpc) or 0) < 16, 10, step=0.25)
    q = props(rpc, "subtitleenabled", "currentsubtitle", "time")
    shot = run.shot("01-subtitle")
    share = subtitle_bar_share(shot)
    run.check("subtitle: the DVD subpicture stream is listed and shown on screen",
              len(subs) == 1 and q.get("subtitleenabled") and sub_err is None and share >= 0.8,
              subtitles=[(x.get("index"), x.get("language")) for x in subs],
              enabled=q.get("subtitleenabled"), yellow_share=share,
              time=q.get("time") and secs(q["time"]), error=sub_err)

    streams = p.get("audiostreams") or []
    codecs = [s.get("codec") for s in streams]
    langs = [s.get("language") for s in streams]
    run.check(f"audio: {AUDIO} audio streams with distinct codecs",
              len(streams) == AUDIO and len(set(codecs)) == AUDIO, codecs=codecs, languages=langs)

    for s in streams:
        idx = s.get("index")
        err = None
        try:
            rpc.call("Player.SetAudioStream", {"playerid": pid, "stream": idx})
        except RuntimeError as e:
            err = str(e)
        cur = wait_for(lambda: (lambda c: c if c and c.get("index") == idx else None)(
            props(rpc, "currentaudiostream").get("currentaudiostream")), 5, step=0.25)
        ok, t1, t2 = advancing(rpc)
        run.check(f"audio: switch to stream {idx} ({s.get('codec')}) and keep playing",
                  cur is not None and ok and err is None,
                  current=cur and cur.get("codec"), channels=cur and cur.get("channels"),
                  t1=t1, t2=t2, error=err)
    # Kodi flushes on an audio switch and drops the subpicture on screen until
    # the disc sends the next one; recorded here, not checked.
    shot = run.shot("02-audio")
    print("  subtitle bar after audio switches: yellow_share=%s" % subtitle_bar_share(shot), flush=True)

    stop(rpc)
    run.check("app still alive at the end", wait_for(lambda: rpc.call("JSONRPC.Ping") == "pong", 10))
    return finish(run, a, bundle_id, started)


if __name__ == "__main__":
    sys.exit(main())
