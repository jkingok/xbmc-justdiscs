#!/usr/bin/env python3
"""Blu-ray HDMV menu and codec test for JustDiscs.

Plays a self-authored Blu-ray ISO (make_test_bluray.py) over HTTP and checks
that its disc menu opens, that the menu's buttons start the right title and
chapter, that seeking works, and that every audio format on the disc plays.
Guards the Blu-ray part of the FFmpeg trimming (JUSTDISCS_DVD_FFMPEG) too.

With --app it installs and runs the app in the tvOS simulator. Without it, it
drives a player that is already running on this computer. With --url it plays an
ISO that is served already, such as by discd, instead of serving one itself.

Usage:
  e2e_bluray.py [--app PATH/JustDiscs.app] [--device NAME]
                [--iso DiscRevival-BD-Test.iso | --url URL] [--out results-DIR]
"""
import argparse
import json
import os
import plistlib
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import range_server  # noqa: E402
from e2e_sim import (KodiRPC, Run, chapters, finish, open_disc, press, read_http_log,  # noqa: E402
                     secs, sh, stop, wait_for)

AUDIO = 4  # AC-3, LPCM, TrueHD, DTS


def playing_time(rpc):
    t = (rpc.props("time") or {}).get("time")
    return secs(t) if t else None


def advancing(rpc, timeout=5):
    # With a BD-J menu the time moves in steps of a second.
    t1 = playing_time(rpc)
    t2 = t1 is not None and wait_for(lambda: (lambda t: t if t and t > t1 else None)(playing_time(rpc)),
                                     timeout, step=0.5)
    return bool(t2), t1, t2


def seek(rpc, seconds):
    rpc.call("Player.Seek", {"playerid": rpc.player_id(), "value": {
        "time": {"hours": 0, "minutes": 0, "seconds": seconds, "milliseconds": 0}}})


def launch(app, device):
    with open(os.path.join(app, "Info.plist"), "rb") as f:
        bundle_id = plistlib.load(f)["CFBundleIdentifier"]
    if "Booted" not in sh("xcrun", "simctl", "list", "devices", "booted"):
        if not device:
            sys.exit("No simulator booted; pass --device")
        sh("xcrun", "simctl", "boot", device)
    sh("xcrun", "simctl", "bootstatus", "booted", "-b")
    sh("xcrun", "simctl", "terminate", "booted", bundle_id, check=False)
    sh("xcrun", "simctl", "install", "booted", app)
    sh("xcrun", "simctl", "launch", "booted", bundle_id)
    return bundle_id


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app")
    ap.add_argument("--device")
    ap.add_argument("--iso", default=os.path.join(HERE, "DiscRevival-BD-Test.iso"))
    ap.add_argument("--url")
    ap.add_argument("--port", type=int, default=8002)
    ap.add_argument("--out", default=os.path.join(os.getcwd(), time.strftime("results-bluray-%Y%m%d-%H%M%S")))
    ap.add_argument("--keep-running", action="store_true")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    run = Run(a.out)
    if not a.app:
        run.shot = lambda name: None
    started = time.time()

    if not a.url and not os.path.exists(a.iso):
        print(f"Building test ISO {a.iso}", flush=True)
        sh(os.path.join(HERE, "make_test_bluray.py"), a.iso, capture=False)

    http_log = os.path.join(a.out, "http.jsonl")
    url = a.url
    if not url:
        srv = range_server.make_server(os.path.dirname(os.path.abspath(a.iso)), a.port, http_log, "127.0.0.1")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{a.port}/{os.path.basename(a.iso)}"

    bundle_id = launch(a.app, a.device) if a.app else None

    def done():
        if a.app:
            return finish(run, a, bundle_id, started)
        passed = all(c["ok"] for c in run.checks)
        with open(os.path.join(a.out, "report.json"), "w") as f:
            json.dump({"passed": passed, "checks": run.checks}, f, indent=2)
        print(f"\n{'PASSED' if passed else 'FAILED'}: "
              f"{sum(c['ok'] for c in run.checks)}/{len(run.checks)} checks, results in {a.out}")
        return 0 if passed else 1

    rpc = KodiRPC()
    if not run.check("launch: JSON-RPC answers on 127.0.0.1:9090", rpc.connect(180)):
        return done()
    time.sleep(5)

    mode = rpc.call("Settings.GetSettingValue", {"setting": "disc.playback"})["value"]
    run.check("settings: Blu-rays open with their disc menu", mode == 2, value=mode)

    has_menu = open_disc(rpc, url)
    time.sleep(3)
    run.shot("bd-01-menu")
    run.check("open: player started with a Blu-ray menu", has_menu)
    if not a.url:
        ranged = [r for r in read_http_log(http_log) if r["status"] == 206]
        run.check("open: ISO read with Range requests", len(ranged) > 0, ranged=len(ranged))

    press(rpc, "Input.Down", "Input.Select")
    c = wait_for(lambda: (lambda c: c if c and c[1] == 3 else None)(chapters(rpc)), 8, step=0.25)
    run.shot("bd-02-chapter2")
    run.check("chapter: 'Chapter 2' button starts title 1 at chapter 2 of 3", c and c[0] == 2, chapter=c)
    ok, t1, t2 = advancing(rpc)
    run.check("play: H.264 playback time advances", ok, t1=t1, t2=t2)

    # Any later, the player reads to the end of the title at once and reports the menu's time.
    seek(rpc, 20)
    time.sleep(1.5)
    t = playing_time(rpc)
    run.check("seek: time moves to ~20 s", t and t >= 19, time=t)

    p = rpc.props("audiostreams", "subtitles") or {}
    streams = p.get("audiostreams") or []
    run.check(f"streams: {AUDIO} audio formats and a PGS subtitle",
              len({s.get("codec") for s in streams}) == AUDIO and len(p.get("subtitles") or []) == 1,
              audio=[(s.get("codec"), s.get("language")) for s in streams],
              subtitles=[(s.get("codec"), s.get("language")) for s in p.get("subtitles") or []])
    for s in streams:
        seek(rpc, 2)
        rpc.call("Player.SetAudioStream", {"playerid": rpc.player_id(), "stream": s["index"]})
        cur = wait_for(lambda: (lambda c: c if c and c.get("index") == s["index"] else None)(
            (rpc.props("currentaudiostream") or {}).get("currentaudiostream")), 5, step=0.25)
        time.sleep(1)
        ok, t1, t2 = advancing(rpc)
        run.check(f"audio: {s.get('codec')} plays", cur and ok, channels=cur and cur.get("channels"), t1=t1, t2=t2)

    rpc.call("Player.SetSubtitle", {"playerid": rpc.player_id(), "subtitle": 0, "enable": True})
    seek(rpc, 0)
    time.sleep(3)
    run.shot("bd-03-subtitle")

    stop(rpc)
    has_menu = open_disc(rpc, url)
    time.sleep(3)
    press(rpc, "Input.Down", "Input.Down", "Input.Select")
    got = wait_for(lambda: (lambda p, c: (p, c) if c and c[1] == 1 and p and secs(p["totaltime"]) >= 18 else None)(
        rpc.props("totaltime"), chapters(rpc)), 8, step=0.25)
    run.shot("bd-04-title2")
    total = got and secs(got[0]["totaltime"])
    run.check("title: 'Title 2' button starts the 20 s single-chapter title",
              has_menu and got and 18 <= total <= 22, totaltime=total)

    stop(rpc)
    run.check("app still alive at the end", wait_for(lambda: rpc.call("JSONRPC.Ping") == "pong", 10))
    return done()


if __name__ == "__main__":
    sys.exit(main())
