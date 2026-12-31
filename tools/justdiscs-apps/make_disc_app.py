#!/usr/bin/env python3
"""Turn a small Java program into a Blu-ray ISO that starts it (a BD-J disc).

SOURCE is one .java file, or a folder. Everything else in the folder, such as
pictures and texts, goes into the disc's jar next to the classes; so do the
FILES. The program finds them with getResource(). It must have one class that
implements javax.tv.xlet.Xlet, without a package.

Playlist 0 is a plain background, which the program can play: Blu-ray players
draw a program's graphics over video.

Needs a JDK, ffmpeg with libx264, and mkisofs/genisoimage or macOS's hdiutil.

Usage: make_disc_app.py --jar libbluray-j2se-<version>.jar Hello.java [FILES] [-o Hello.iso]
"""
import argparse
import glob
import os
import re
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "justdiscs-test"))
import make_test_bluray as bluray  # noqa: E402


def find_xlet(sources):
    found = []
    for path in sources:
        with open(path, encoding="utf-8") as f:
            if re.search(r"\bimplements\b[^{]*\bXlet\b", f.read()):
                found.append(os.path.splitext(os.path.basename(path))[0])
    if len(found) != 1:
        sys.exit(f"Need one class that implements Xlet, found {len(found)}: {' '.join(found)}")
    return found[0]


def make_jar(tmp, javac, api, sources, files):
    classes, jar = os.path.join(tmp, "classes"), os.path.join(tmp, "app.jar")
    done = subprocess.run([javac, "-nowarn", "-Xlint:-options", "-XDsuppressNotes", "--release", "8", "-encoding", "UTF-8",
                           "-cp", api, "-d", classes, *sources])
    if done.returncode:
        sys.exit("The program doesn't compile")
    with zipfile.ZipFile(jar, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(glob.glob(os.path.join(classes, "**", "*.class"), recursive=True)):
            z.write(path, os.path.relpath(path, classes))
        for path, name in files:
            z.write(path, name)
    with open(jar, "rb") as f:
        return f.read()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="a .java file or a folder")
    ap.add_argument("files", nargs="*", help="more files for the jar")
    ap.add_argument("--jar", required=True, help="libbluray-j2se-<version>.jar, to compile against")
    ap.add_argument("-o", "--out", help="default: the source's name with .iso, in this folder")
    ap.add_argument("--colour", default="navy", help="of the background, as ffmpeg names it")
    a = ap.parse_args()

    source = os.path.abspath(a.source)
    files = [(f, os.path.basename(f)) for f in a.files]
    if os.path.isdir(source):
        found = sorted(f for f in glob.glob(os.path.join(source, "**", "*"), recursive=True) if os.path.isfile(f))
        sources = [f for f in found if f.endswith(".java")]
        files += [(f, os.path.relpath(f, source)) for f in found if not f.endswith(".java")]
    else:
        sources = [source]
    xlet = find_xlet(sources)
    out = os.path.abspath(a.out or os.path.splitext(os.path.basename(source))[0] + ".iso")
    java_home = os.environ.get("JAVA_HOME")
    javac = os.path.join(java_home, "bin", "javac") if java_home else "javac"

    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "disc")
        bluray.write(root, "BDMV/JAR/00000.jar", make_jar(tmp, javac, a.jar, sources, files))
        bluray.write(root, "BDMV/BDJO/00000.bdjo", bluray.bdjo(xlet))
        stream = os.path.join(tmp, "0.m2ts")
        size = f"size={bluray.W}x{bluray.H}:rate={bluray.FPS}"
        bluray.encode(stream, [(f"color=c={a.colour}:{size}", 2)])
        clip = bluray.Clip(stream, [(bluray.PID_VIDEO, bluray.H264, "")])
        for prefix in ("BDMV", "BDMV/BACKUP"):
            bluray.write(root, f"{prefix}/index.bdmv", bluray.index_bdmv(True))
            bluray.write(root, f"{prefix}/MovieObject.bdmv", bluray.movie_objects())
            bluray.write(root, f"{prefix}/PLAYLIST/00000.mpls", clip.mpls("00000", 2, [0], still=2))
            bluray.write(root, f"{prefix}/CLIPINF/00000.clpi", clip.clpi(2))
        bluray.write(root, "BDMV/STREAM/00000.m2ts", b"".join(clip.packets))
        os.makedirs(os.path.join(root, "CERTIFICATE"))
        bluray.make_iso(root, out)
    print(out)


if __name__ == "__main__":
    main()
