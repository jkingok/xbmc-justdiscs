#!/usr/bin/env python3
"""End-to-end DVD-ISO playback test for JustDiscs in the tvOS simulator.

Serves a self-authored test DVD ISO over HTTP (with byte ranges), installs
and launches the app in a booted Apple TV simulator, then drives it through
JSON-RPC on 127.0.0.1:9090 (on by default; the simulator shares the Mac's
loopback) and checks that:

  http    the first-run password prompt turns on JSON-RPC over HTTP, which
          refuses requests without the password
  open    the ISO opens over HTTP, VideoPlayer reports a disc menu, and
          the reads arrive as Range requests
  chapter menu button 2 ("Chapter 2") starts title 1 at chapter 2 of 3
  play    playback time advances
  seek    seeking moves the playback time
  title   menu button 3 ("Title 2") starts the 10 s, 1-chapter title 2

Writes report.json, screenshots, the HTTP request log, the app log and any
crash reports into --out, and exits non-zero if any check fails.

Usage:
  e2e_sim.py --app PATH/JustDiscs.app [--device "Apple TV 4K (4th generation)"]
             [--iso DiscRevival-Test.iso] [--out results-DIR] [--keep-running]
"""
import argparse
import base64
import glob
import json
import os
import plistlib
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import range_server  # noqa: E402

RPC_PORT = 9090
HTTP_PORT = 8080
HTTP_PASSWORD = "justdiscs"


class KodiRPC:
    """JSON-RPC over Kodi's raw TCP transport (no framing; notifications interleave)."""

    def __init__(self, host="127.0.0.1", port=RPC_PORT):
        self.addr = (host, port)
        self.sock = None
        self.buf = ""
        self.next_id = 1
        self.decoder = json.JSONDecoder()

    def connect(self, timeout):
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                self.sock = socket.create_connection(self.addr, timeout=5)
                self.sock.settimeout(10)
                if self.call("JSONRPC.Ping") == "pong":
                    return True
            except (OSError, ValueError):
                self.sock = None
            time.sleep(2)
        return False

    def call(self, method, params=None):
        rid = self.next_id
        self.next_id += 1
        msg = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            msg["params"] = params
        self.sock.sendall(json.dumps(msg).encode())
        while True:
            while self.buf.strip():
                self.buf = self.buf.lstrip()
                try:
                    obj, end = self.decoder.raw_decode(self.buf)
                except ValueError:
                    break
                self.buf = self.buf[end:]
                if obj.get("id") == rid:
                    if "error" in obj:
                        raise RuntimeError(f"{method}: {obj['error']}")
                    return obj.get("result")
            data = self.sock.recv(65536)
            if not data:
                raise OSError("JSON-RPC connection closed")
            self.buf += data.decode("utf-8", "replace")

    def labels(self, *names):
        return self.call("XBMC.GetInfoLabels", {"labels": list(names)})

    def booleans(self, *names):
        return self.call("XBMC.GetInfoBooleans", {"booleans": list(names)})

    def player_id(self):
        players = self.call("Player.GetActivePlayers") or []
        return players[0]["playerid"] if players else None

    def props(self, *names):
        pid = self.player_id()
        if pid is None:
            return None
        return self.call("Player.GetProperties", {"playerid": pid, "properties": list(names)})


def secs(t):
    return t["hours"] * 3600 + t["minutes"] * 60 + t["seconds"] + t["milliseconds"] / 1000


def sh(*cmd, check=True, capture=True):
    r = subprocess.run(cmd, capture_output=capture, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed: {r.stderr.strip()}")
    return r.stdout.strip() if capture else ""


def wait_for(pred, timeout, step=0.5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            v = pred()
            if v:
                return v
        except (RuntimeError, OSError, KeyError, TypeError):
            pass
        time.sleep(step)
    return None


class Run:
    def __init__(self, out):
        self.out = out
        self.checks = []

    def check(self, name, ok, **detail):
        self.checks.append({"name": name, "ok": bool(ok), **detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name} {json.dumps(detail) if detail else ''}", flush=True)
        return ok

    def shot(self, name):
        path = os.path.join(self.out, f"{name}.png")
        sh("xcrun", "simctl", "io", "booted", "screenshot", path, check=False)
        return path


def read_http_log(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def chapters(rpc):
    """(chapter, count) as ints; the info labels are zero-padded ("02")."""
    l = rpc.labels("Player.Chapter", "Player.ChapterCount")
    try:
        return int(l["Player.Chapter"]), int(l["Player.ChapterCount"])
    except (KeyError, TypeError, ValueError):
        return None


def open_disc(rpc, url):
    rpc.call("Player.Open", {"item": {"file": url}, "options": {"resume": False}})
    if not wait_for(lambda: rpc.player_id() is not None, 30):
        return False
    return wait_for(lambda: rpc.booleans("VideoPlayer.HasMenu")["VideoPlayer.HasMenu"], 20)


def press(rpc, *methods, gap=1.0):
    for m in methods:
        rpc.call(m)
        time.sleep(gap)


def set_http_password(rpc):
    """Answer the first-run password prompt, if it's showing."""
    modal = "System.HasActiveModalDialog"

    def closed():
        if not rpc.booleans(modal)[modal]:
            return True
        rpc.call("Input.SendText", {"text": HTTP_PASSWORD, "done": True})
        return False

    return wait_for(closed, 30, step=2)


def http_ping(password=None):
    """HTTP status of a JSONRPC.Ping, or None if nothing answers."""
    req = urllib.request.Request(f"http://127.0.0.1:{HTTP_PORT}/jsonrpc",
                                 json.dumps({"jsonrpc": "2.0", "id": 1, "method": "JSONRPC.Ping"}).encode(),
                                 {"Content-Type": "application/json"})
    if password:
        req.add_header("Authorization", "Basic " + base64.b64encode(f"kodi:{password}".encode()).decode())
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError:
        return None


def stop(rpc):
    pid = rpc.player_id()
    if pid is not None:
        rpc.call("Player.Stop", {"playerid": pid})
    wait_for(lambda: rpc.player_id() is None, 15)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", required=True, help="built JustDiscs .app for appletvsimulator")
    ap.add_argument("--device", help="simulator name or UDID to boot if none is booted")
    ap.add_argument("--iso", default=os.path.join(HERE, "DiscRevival-Test.iso"))
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--out", default=os.path.join(os.getcwd(), time.strftime("results-%Y%m%d-%H%M%S")))
    ap.add_argument("--keep-running", action="store_true", help="leave the app running at the end")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    run = Run(a.out)
    started = time.time()

    if not os.path.exists(a.iso):
        print(f"Building test ISO {a.iso}", flush=True)
        sh(os.path.join(HERE, "make-test-dvd.sh"), a.iso, capture=False)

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
    time.sleep(5)  # let the home screen settle
    run.shot("00-first-run")
    set_http_password(rpc)
    run.shot("01-home")
    without, with_password = http_ping(), http_ping(HTTP_PASSWORD)
    run.check("http: JSON-RPC over HTTP needs the password", without == 401 and with_password == 200,
              without=without, with_password=with_password)

    # open: menu over HTTP
    has_menu = open_disc(rpc, url)
    time.sleep(3)  # menu still + NAV packet with the buttons
    run.shot("02-menu")
    reqs = [r for r in read_http_log(http_log) if r["path"].endswith(".iso")]
    ranged = [r for r in reqs if r["status"] == 206]
    run.check("open: player started with a DVD menu", has_menu)
    run.check("open: ISO read with Range requests", len(ranged) > 0,
              requests=len(reqs), ranged=len(ranged))

    # chapter: button 2
    press(rpc, "Input.Down", "Input.Select")
    # title 1 is only 30 s long, so poll briefly and move on quickly
    lab = wait_for(lambda: (lambda c: c if c and c[1] == 3 else None)(chapters(rpc)), 8, step=0.25)
    run.shot("03-chapter2")
    run.check("chapter: 'Chapter 2' button starts title 1 at chapter 2 of 3",
              lab and lab[0] == 2, chapter=lab and lab[0], count=lab and lab[1])

    # play: time advances
    t1 = (rpc.props("time") or {}).get("time")
    time.sleep(2)
    t2 = (rpc.props("time") or {}).get("time")
    run.check("play: playback time advances", t1 and t2 and secs(t2) > secs(t1),
              t1=t1 and secs(t1), t2=t2 and secs(t2))

    # seek: jump to 25 s into the 30 s title
    pid = rpc.player_id()
    before = len(read_http_log(http_log))
    seek_error = None
    try:
        if pid is not None:
            rpc.call("Player.Seek", {"playerid": pid, "value": {"time": {"hours": 0, "minutes": 0, "seconds": 25, "milliseconds": 0}}})
    except RuntimeError as e:
        seek_error = str(e)
    time.sleep(1.5)
    t3 = (rpc.props("time") or {}).get("time")
    run.check("seek: time moves to ~25 s", t3 and secs(t3) >= 22, time=t3 and secs(t3),
              new_requests=len(read_http_log(http_log)) - before, error=seek_error)
    run.shot("04-seek")

    # title: button 3 after reopening
    stop(rpc)
    has_menu = open_disc(rpc, url)
    time.sleep(3)
    press(rpc, "Input.Down", "Input.Down", "Input.Select")
    got = wait_for(lambda: (lambda p, c: (p, c) if c and c[1] == 1 and p and secs(p["totaltime"]) > 0 else None)(
        rpc.props("totaltime"), chapters(rpc)), 8, step=0.25)
    run.shot("05-title2")
    total = got and secs(got[0]["totaltime"])
    run.check("title: 'Title 2' button starts the 10 s single-chapter title",
              has_menu and got and 8 <= total <= 12, totaltime=total)

    stop(rpc)
    run.check("app still alive at the end", wait_for(lambda: rpc.call("JSONRPC.Ping") == "pong", 10))
    return finish(run, a, bundle_id, started)


def finish(run, a, bundle_id, started):
    data = sh("xcrun", "simctl", "get_app_container", "booted", bundle_id, "data", check=False)
    # the log is named after APP_NAME_LC, e.g. justdiscs.log
    app_name = os.path.splitext(os.path.basename(a.app.rstrip("/")))[0]
    logs = glob.glob(os.path.join(data, "**", f"{app_name.lower()}.log"), recursive=True) if data else []
    errors = []
    if logs:
        shutil.copy(logs[0], os.path.join(a.out, "kodi.log"))
        with open(logs[0], errors="replace") as f:
            errors = [line.rstrip() for line in f if " error <" in line.lower()]
    # crash reports written by the app during this run
    crashes = [p for p in glob.glob(os.path.expanduser(f"~/Library/Logs/DiagnosticReports/{app_name}*.ips"))
               if os.path.getmtime(p) >= started]
    for p in crashes:
        shutil.copy(p, a.out)
    run.check("no crash reports", not crashes, crashes=[os.path.basename(p) for p in crashes])
    if not a.keep_running:
        sh("xcrun", "simctl", "terminate", "booted", bundle_id, check=False)
    report = {"app": a.app, "bundle_id": bundle_id, "seconds": round(time.time() - started),
              "passed": all(c["ok"] for c in run.checks) and bool(run.checks),
              "checks": run.checks, "kodi_log_errors": errors[-50:]}
    with open(os.path.join(a.out, "report.json"), "w") as f:
        json.dump(report, f, indent=2)
    print(f"\n{'PASSED' if report['passed'] else 'FAILED'}: "
          f"{sum(c['ok'] for c in run.checks)}/{len(run.checks)} checks, results in {a.out}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
