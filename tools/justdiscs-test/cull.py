#!/usr/bin/env python3
"""Greedy feature cull for JustDiscs, guarded by the DVD e2e test.

Each step adds CMake arguments on top of every earlier step that passed. A
step is a clean simulator build plus e2e_sim.py; it is kept only if the build
succeeds and all e2e checks pass. Results (app size, build times, verdict) are
appended to <root>/results.json and <root>/results.md, and a rerun skips steps
already recorded, so the run can be resumed.

    ./cull.py --src ~/justdiscs --root ~/justdiscs-cull \
              --device "Apple TV 4K (4th generation)"

tools/depends must already be configured for tvos-simulator in --src.
"""
import argparse
import glob
import json
import os
import shlex
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

# name -> extra CMake arguments. Order matters: cheapest/least risky first.
STEPS = [
    ("baseline", []),
    ("no-udfread", ["-DENABLE_UDFREAD=OFF"]),
    ("no-webserver", ["-DENABLE_MICROHTTPD=OFF"]),
    # FFmpeg steps install into the depends prefix, so later steps pick up
    # their FFmpeg even if the step is reverted.
    ("dvd-ffmpeg", ["-DENABLE_INTERNAL_FFMPEG=ON", "-DJUSTDISCS_DVD_FFMPEG=ON"]),
    # Rebuilds the DVD-only FFmpeg without dav1d.
    ("no-dav1d", ["-DENABLE_INTERNAL_FFMPEG=ON"]),
    ("no-exiv2", ["-DJUSTDISCS_NO_EXIV2=ON"]),
    ("no-taglib", ["-DJUSTDISCS_NO_TAGLIB=ON"]),
    ("minimal-curl", ["-DENABLE_INTERNAL_CURL=ON", "-DJUSTDISCS_MINIMAL_CURL=ON"]),
]


def run(cmd, log, cwd=None):
    with open(log, "a") as f:
        f.write("\n$ " + " ".join(shlex.quote(c) for c in cmd) + "\n")
        f.flush()
        t = time.monotonic()
        rc = subprocess.call(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT)
    return rc, round(time.monotonic() - t)


def du_kb(path):
    out = subprocess.check_output(["du", "-sk", path], text=True)
    return int(out.split()[0])


def build(args, src, bdir, config, log):
    r = {}
    rc, r["configure_s"] = run(
        ["make", "-C", os.path.join(src, "tools/depends/target/cmakebuildsys"),
         "BUILD_DIR=" + bdir, "CMAKE_EXTRA_ARGUMENTS=" + " ".join(args)], log)
    if rc:
        return r, "configure failed"
    proj = glob.glob(os.path.join(bdir, "*.xcodeproj"))
    if not proj:
        return r, "no Xcode project"
    jobs = str(os.cpu_count() or 4)
    rc, r["build_s"] = run(
        ["xcodebuild", "-project", proj[0], "-target", "justdiscs",
         "-configuration", config, "-sdk", "appletvsimulator",
         "-jobs", jobs, "CODE_SIGNING_ALLOWED=NO", "build"], log, cwd=bdir)
    if rc:
        return r, "build failed"
    apps = glob.glob(os.path.join(bdir, "build", config + "-appletvsimulator", "*.app"))
    if not apps:
        return r, "no .app"
    app = apps[0]
    exe = os.path.join(app, os.path.splitext(os.path.basename(app))[0])
    r["app"] = app
    r["app_kb"] = du_kb(app)
    r["exe_kb"] = os.path.getsize(exe) // 1024 if os.path.exists(exe) else None
    return r, None


def write_md(root, results):
    lines = ["| # | step | kept | app MB | exe MB | configure s | build s | e2e | streams | note |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(results):
        mb = lambda k: "%.1f" % (r[k] / 1024) if r.get(k) else ""
        lines.append("| %d | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            i, r["step"], "yes" if r["kept"] else "no", mb("app_kb"), mb("exe_kb"),
            r.get("configure_s", ""), r.get("build_s", ""), r.get("e2e", ""),
            r.get("streams", ""), r.get("note", "")))
    with open(os.path.join(root, "results.md"), "w") as f:
        f.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--src", required=True, help="JustDiscs source tree")
    ap.add_argument("--root", required=True, help="work and results directory")
    ap.add_argument("--device", required=True, help="simulator name or UDID")
    ap.add_argument("--iso", help="passed on to e2e_sim.py")
    ap.add_argument("--streams-iso", help="also run e2e_streams.py on this ISO (reported, not a guard)")
    ap.add_argument("--config", default="Release")
    ap.add_argument("--only", help="comma-separated step names to run")
    ap.add_argument("--keep-builds", action="store_true")
    a = ap.parse_args()

    src, root = os.path.abspath(a.src), os.path.abspath(a.root)
    os.makedirs(root, exist_ok=True)
    rpath = os.path.join(root, "results.json")
    results = json.load(open(rpath)) if os.path.exists(rpath) else []
    done = {r["step"] for r in results}
    kept = [arg for r in results if r["kept"] for arg in r["args"]]
    only = set(a.only.split(",")) if a.only else None
    commit = subprocess.check_output(["git", "-C", src, "rev-parse", "--short", "HEAD"],
                                     text=True).strip()

    for name, args in STEPS:
        if name in done or (only and name not in only):
            continue
        bdir = os.path.join(root, "build-" + name)
        out = os.path.join(root, "results", name)
        shutil.rmtree(bdir, ignore_errors=True)
        os.makedirs(out, exist_ok=True)
        log = os.path.join(out, "build.log")
        all_args = kept + args
        print("== %s: %s" % (name, " ".join(all_args) or "(no extra args)"), flush=True)

        r, err = build(all_args, src, bdir, a.config, log)
        r.update(step=name, args=args, all_args=all_args, commit=commit, config=a.config)
        if err:
            r.update(kept=False, e2e="", note=err + " (see results/%s/build.log)" % name)
        else:
            cmd = [sys.executable, os.path.join(HERE, "e2e_sim.py"), "--app", r["app"],
                   "--device", a.device, "--out", os.path.join(out, "e2e")]
            if a.iso:
                cmd += ["--iso", a.iso]
            rc, r["e2e_s"] = run(cmd, log)
            rep = os.path.join(out, "e2e", "report.json")
            checks = json.load(open(rep)).get("checks", []) if os.path.exists(rep) else []
            passed = sum(1 for c in checks if c.get("ok"))
            r["e2e"] = "%d/%d" % (passed, len(checks))
            r["kept"] = rc == 0
            if rc:
                r["note"] = "e2e failed"
            elif a.streams_iso:
                sout = os.path.join(out, "streams")
                run([sys.executable, os.path.join(HERE, "e2e_streams.py"), "--app", r["app"],
                     "--device", a.device, "--iso", a.streams_iso, "--out", sout], log)
                rep = os.path.join(sout, "report.json")
                checks = json.load(open(rep)).get("checks", []) if os.path.exists(rep) else []
                r["streams"] = "%d/%d" % (sum(1 for c in checks if c.get("ok")), len(checks))
        r.pop("app", None)
        if r["kept"]:
            kept += args
        results.append(r)
        json.dump(results, open(rpath, "w"), indent=2)
        write_md(root, results)
        print("   -> %s %s app=%s KB" % ("KEPT" if r["kept"] else "REVERTED",
                                         r.get("e2e", ""), r.get("app_kb")), flush=True)
        if not a.keep_builds:
            shutil.rmtree(bdir, ignore_errors=True)

    print(open(os.path.join(root, "results.md")).read())


if __name__ == "__main__":
    main()
