#!/usr/bin/env python3
"""Author a small, self-made Blu-ray ISO with a real HDMV menu.

The menu has three buttons (Play / Chapter 2 / Title 2). Title 1 is 30 s with
3 chapters, 4 audio formats (AC-3, LPCM, TrueHD, DTS) and a PGS subtitle;
title 2 is 20 s with 1 chapter. Both return to the menu when they end. The
video is H.264. No commercial content is involved.

ffmpeg makes the streams. The menu (an IGS stream) and the disc's navigation
files (index, MovieObject, playlists, clip information) are written here, as
no free authoring tool writes HDMV menus.

With --bdj the menu is a Java one instead (MenuXlet.java), compiled against
libbluray's libbluray-j2se-<version>.jar.

With --protected the disc has an AACS folder, or AACS and BDSVM, and clear
streams, like an image that was decrypted in place. Kodi refuses that file;
discd serves it without those folders.

Needs ffmpeg with libx264, and mkisofs/genisoimage or macOS's hdiutil. --bdj
also needs a JDK that can compile for Java 8.

Usage: make_test_bluray.py [--bdj LIBBLURAY_JAR] [--protected {aacs,bdplus}] [DiscRevival-BD-Test.iso]
"""
import argparse
import os
import shutil
import struct
import subprocess
import tempfile
import zipfile

W, H = 1920, 1080
FPS = "24000/1001"
RATE_CODE = 1  # 23.976
PID_PMT, PID_PCR = 0x100, 0x1001
PID_VIDEO, PID_AUDIO, PID_PG, PID_IG = 0x1011, 0x1100, 0x1200, 0x1400
H264, LPCM, AC3, DTS, TRUEHD, PGS, IGS = 0x1B, 0x80, 0x81, 0x82, 0x83, 0x90, 0x91
AUDIO = [(AC3, "eng"), (LPCM, "fra"), (TRUEHD, "deu"), (DTS, "spa")]
BUTTONS = ["Play", "Chapter 2", "Title 2"]
SUB_START, SUB_END = 1, 29
BTN_X, BTN_Y, BTN_W, BTN_H, BTN_STEP = 610, 380, 700, 130, 180


def u8(v):
    return struct.pack(">B", v)


def u16(v):
    return struct.pack(">H", v)


def u24(v):
    return struct.pack(">I", v)[1:]


def u32(v):
    return struct.pack(">I", v)


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


# --- Streams ----------------------------------------------------------------

def has_drawtext():
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True)
    return " drawtext " in out.stdout


def text(label, y, size=72):
    if not has_drawtext():
        return ""
    return f",drawtext=text='{label}':fontsize={size}:fontcolor=white:x=(w-tw)/2:y={y}"


def encode(out, sources, audio=(), sup=None):
    """sources: (lavfi video, seconds) pieces joined end to end."""
    args, maps = [], []
    for src, seconds in sources:
        args += ["-f", "lavfi", "-t", str(seconds), "-i", src]
    total = sum(s for _, s in sources)
    for i in range(len(audio)):
        args += ["-f", "lavfi", "-t", str(total), "-i",
                 f"sine=frequency={330 * (i + 1)}:sample_rate=48000"]
        maps += ["-map", f"{len(sources) + i}:a"]
    if sup:
        # ffmpeg starts every input at zero
        args += ["-itsoffset", str(SUB_START), "-i", sup]
        maps += ["-map", f"{len(sources) + len(audio)}:s", "-c:s", "copy"]
    joined = "".join(f"[{i}:v]" for i in range(len(sources)))
    args += ["-filter_complex", f"{joined}concat=n={len(sources)}:v=1,format=yuv420p[v]",
             "-map", "[v]", *maps,
             "-c:v", "libx264", "-preset", "veryfast", "-b:v", "4M", "-maxrate", "10M",
             "-bufsize", "10M", "-profile:v", "high", "-level", "4.1", "-g", "24",
             "-x264-params", "bluray-compat=1:slices=4:open-gop=0:keyint=24:min-keyint=1:scenecut=0"]
    codec = {AC3: ["ac3", "-b:a:{i}", "192k"], LPCM: ["pcm_bluray"], TRUEHD: ["truehd"], DTS: ["dca"]}
    for i, (kind, _) in enumerate(audio):
        args += [f"-c:a:{i}", *(a.format(i=i) for a in codec[kind]), f"-ac:a:{i}", "2"]
    # The PCR and PMT PIDs are the ones ffmpeg uses for m2ts.
    args += ["-strict", "-2", "-mpegts_m2ts_mode", "1", "-f", "mpegts", out]
    ffmpeg(*args)


def rle(rows):
    """PGS/IGS run-length coding of rows of palette indexes, given as (length, colour) runs."""
    out = bytearray()
    for runs in rows:
        for n, c in runs:
            while n:
                k = min(n, 0x3FFF)
                if c == 0:
                    out += bytes([0, k]) if k < 64 else bytes([0, 0x40 | k >> 8, k & 0xFF])
                elif k < 3:
                    out += bytes([c]) * k
                else:
                    out += bytes([0, 0x80 | k, c]) if k < 64 else bytes([0, 0xC0 | k >> 8, k & 0xFF, c])
                n -= k
        out += b"\0\0"
    return bytes(out)


def frame(w, h, border, colour):
    full, side = [(w, colour)], [(border, colour), (w - 2 * border, 0), (border, colour)]
    return rle([full if y < border or y >= h - border else side for y in range(h)])


# Palette index: 1 white, 2 yellow, 3 red (Y, Cr, Cb, alpha)
PALETTE = b"\0\0" + b"".join(bytes(e) for e in [(1, 235, 128, 128, 255), (2, 210, 146, 16, 255),
                                                (3, 63, 240, 102, 255)])


def segment(kind, body):
    return kind, u8(kind) + u16(len(body)) + body


def picture(oid, w, h, data):
    body = u16(w) + u16(h) + data
    assert len(body) < 65000
    return segment(0x15, u16(oid) + u8(0) + u8(0xC0) + u24(len(body)) + body)


VIDEO_DESC = u16(W) + u16(H) + u8(RATE_CODE << 4)


def make_sup(path, start, end):
    """A white bar shown from start to end seconds."""
    w, h, x, y = 800, 80, 560, 900
    show = [segment(0x16, VIDEO_DESC + u16(0) + u8(0x80) + u8(0) + u8(0) + u8(1) +
                    u16(0) + u8(0) + u8(0) + u16(x) + u16(y)),
            segment(0x17, u8(1) + u8(0) + u16(x) + u16(y) + u16(w) + u16(h)),
            segment(0x14, PALETTE), picture(0, w, h, rle([[(w, 1)]] * h)), segment(0x80, b"")]
    hide = [segment(0x16, VIDEO_DESC + u16(1) + u8(0) + u8(0) + u8(0) + u8(0)),
            segment(0x17, u8(1) + u8(0) + u16(x) + u16(y) + u16(w) + u16(h)), segment(0x80, b"")]
    with open(path, "wb") as f:
        for t, segs in ((start, show), (end, hide)):
            for _, seg in segs:
                f.write(b"PG" + u32(int(t * 90000)) + u32(0) + seg)


# --- HDMV commands ----------------------------------------------------------

def cmd(ops, group, sub, imm1=0, imm2=0, branch=0, setop=0, dst=0, src=0):
    return bytes([ops << 5 | group << 3 | sub, imm1 << 7 | imm2 << 6 | branch, 0, setop]) + u32(dst) + u32(src)


def set_gpr(reg, value):
    return cmd(2, 2, 0, imm2=1, setop=1, dst=reg, src=value)


def jump_title(n):
    return cmd(1, 0, 1, imm1=1, branch=1, dst=n)


def play_pl(n):
    return cmd(1, 0, 2, imm1=1, branch=0, dst=n)


def play_pl_mark_from_gpr(n, reg):
    return cmd(2, 0, 2, imm1=1, branch=2, dst=n, src=reg)


# --- Menu -------------------------------------------------------------------

def menu_segments():
    objects = [(0, 6, 1), (1, 16, 2), (2, 16, 3)]  # normal, selected, activated
    actions = [[set_gpr(0, 0), jump_title(1)], [set_gpr(0, 1), jump_title(1)], [jump_title(2)]]
    none = 0xFFFF
    bogs = b""
    n = len(BUTTONS)
    for i, cmds in enumerate(actions):
        bogs += u16(i) + u8(1)  # one button in each button overlap group
        bogs += u16(i) + u16(i + 1) + u8(0) + u16(BTN_X) + u16(BTN_Y + i * BTN_STEP)
        bogs += u16((i - 1) % n) + u16((i + 1) % n) + u16(i) + u16(i)
        bogs += u16(0) + u16(0) + u8(0)
        bogs += u8(0xFF) + u16(1) + u16(1) + u8(0)
        bogs += u8(0xFF) + u16(2) + u16(2)
        bogs += u16(len(cmds)) + b"".join(cmds)
    page = (u8(0) + u8(0) + bytes(8) + b"\0\0" + b"\0\0" + u8(0) + u16(0) + u16(none) + u8(0) +
            u8(n) + bogs)
    comp = u8(0) + bytes(5) + bytes(5) + u24(0) + u8(1) + page
    ics = VIDEO_DESC + u16(0) + u8(0x80) + u8(0xC0) + u24(len(comp)) + comp
    return [segment(0x18, ics), segment(0x14, PALETTE),
            *(picture(o, BTN_W, BTN_H, frame(BTN_W, BTN_H, b, c)) for o, b, c in objects),
            segment(0x80, b"")]


def timestamp(marker, t):
    return bytes([marker << 4 | (t >> 29 & 0xE) | 1, t >> 22 & 0xFF, (t >> 14 & 0xFE) | 1,
                  t >> 7 & 0xFF, (t << 1 & 0xFE) | 1])


def ig_packets(pts, arrival):
    """The menu's display set as 192-byte source packets."""
    out, cc = [], 0
    for _, seg in menu_segments():
        head = timestamp(3, pts) + timestamp(1, pts)
        pes = b"\0\0\1\xbd" + u16(len(seg) + 13) + b"\x81\xc0" + u8(10) + head + seg
        first = True
        while pes:
            chunk, pes = pes[:184], pes[184:]
            pad = 184 - len(chunk)
            adapt = b"" if not pad else b"\0" if pad == 1 else u8(pad - 1) + b"\0" + b"\xff" * (pad - 2)
            out.append(arrival + b"\x47" + u16((0x4000 if first else 0) | PID_IG) +
                       u8((0x30 if pad else 0x10) | cc) + adapt + chunk)
            cc, first = (cc + 1) & 15, False
    return out


class Clip:
    def __init__(self, path, streams, menu=False):
        self.streams = streams
        data = open(path, "rb").read()
        packets = [data[i:i + 192] for i in range(0, len(data), 192)]
        assert all(p[4] == 0x47 and len(p) == 192 for p in packets)
        if menu:
            first = next(i for i, p in enumerate(packets) if self.keyframe(p) is not None)
            packets[first + 1:first + 1] = ig_packets(self.keyframe(packets[first]), packets[first][:4])
        while len(packets) % 32:  # whole aligned units
            packets.append(packets[-1][:4] + b"\x47\x1f\xff\x10" + b"\xff" * 184)
        self.entries = [(i, t) for i, t in ((i, self.keyframe(p)) for i, p in enumerate(packets))
                        if t is not None]
        self.start = self.entries[0][1] // 2
        self.packets = packets

    @staticmethod
    def keyframe(p):
        """The PTS of a packet that starts a random access point of the video, or None."""
        ts = p[4:]
        if (ts[1] & 0x1F) << 8 | ts[2] != PID_VIDEO or not ts[1] & 0x40 or not ts[3] & 0x20:
            return None
        if not ts[4] or not ts[5] & 0x40:
            return None
        b = ts[5 + ts[4] + 9:]
        return (b[0] >> 1 & 7) << 30 | b[1] << 22 | b[2] >> 1 << 15 | b[3] << 7 | b[4] >> 1

    def clpi(self, seconds):
        def attrs(kind, lang):
            if kind == H264:
                body = u8(kind) + u8(6 << 4 | RATE_CODE) + u8(3 << 4)
            elif kind in (PGS, IGS):
                body = u8(kind) + lang.encode()
            else:
                body = u8(kind) + u8(3 << 4 | 1) + lang.encode()
            return u8(21) + body.ljust(21, b"\0")

        end = self.start + int(seconds * 45000)
        info = (bytes(2) + u8(1) + u8(1) + u32(0) + u32(6000000) + u32(len(self.packets)) + bytes(128) +
                u16(30) + u8(0x80) + b"HDMV" + bytes(25))
        seq = u8(0) + u8(1) + u32(0) + u8(1) + u8(0) + u16(PID_PCR) + u32(0) + u32(self.start) + u32(end)
        prog = (u8(0) + u8(1) + u32(0) + u16(PID_PMT) + u8(len(self.streams)) + u8(0) +
                b"".join(u16(pid) + attrs(kind, lang) for pid, kind, lang in self.streams))
        coarse, fine, last = [], [], None
        for spn, pts in self.entries:
            t = pts // 2
            key = (t >> 18, spn >> 17)
            if key != last:
                coarse.append(u32(len(fine) << 14 | t >> 18) + u32(spn))
                last = key
            fine.append(u32(1 << 28 | (t >> 8 & 0x7FF) << 17 | spn & 0x1FFFF))
        table = u32(4 + 8 * len(coarse)) + b"".join(coarse) + b"".join(fine)
        bits = 1 << 34 | len(coarse) << 18 | len(fine)
        cpi = u16(1) + u8(0) + u8(1) + u16(PID_VIDEO) + bits.to_bytes(6, "big") + u32(14) + table
        blocks = [u32(len(b)) + b for b in (info, seq, prog, cpi, b"")]
        offsets, pos = [], 40
        for b in blocks:
            offsets.append(pos)
            pos += len(b)
        head = b"HDMV0200" + b"".join(u32(o) for o in offsets[1:]) + u32(0)
        return head.ljust(40, b"\0") + b"".join(blocks)

    def mpls(self, name, seconds, marks, still=0):
        def stream(pid, kind, lang):
            if kind == H264:
                attr = u8(kind) + u8(6 << 4 | RATE_CODE)
            elif kind in (PGS, IGS):
                attr = u8(kind) + lang.encode()
            else:
                attr = u8(kind) + u8(3 << 4 | 1) + lang.encode()
            return u8(9) + (u8(1) + u16(pid)).ljust(9, b"\0") + u8(5) + attr.ljust(5, b"\0")

        count = [sum(k in kinds for _, k, _ in self.streams)
                 for kinds in ((H264,), (LPCM, AC3, DTS, TRUEHD), (PGS,), (IGS,))]
        stn = bytes(2) + bytes(count) + bytes(8) + b"".join(stream(*s) for s in self.streams)
        item = (name.encode() + b"M2TS" + u16(1) + u8(0) + u32(self.start) +
                u32(self.start + int(seconds * 45000)) + bytes(8) + u8(0) + u8(still) + u16(0) +
                u16(len(stn)) + stn)
        plist = bytes(2) + u16(1) + u16(0) + u16(len(item)) + item
        mark = u16(len(marks)) + b"".join(
            u8(0) + u8(1) + u16(0) + u32(self.start + int(m * 45000)) + u16(0xFFFF) + u32(0) for m in marks)
        app = u32(14) + u8(0) + u8(1) + bytes(12)
        return (b"MPLS0200" + u32(58) + u32(58 + 4 + len(plist)) + u32(0) + bytes(20) + app +
                u32(len(plist)) + plist + u32(len(mark)) + mark)


# --- Disc -------------------------------------------------------------------

def index_bdmv(bdj):
    def hdmv(playback, obj):
        return u32(1 << 30) + u16(playback << 14) + u16(obj) + bytes(4)

    # First play and the top menu are object 0; titles 1 and 2 are objects 1 and 2.
    body = hdmv(1, 0) + hdmv(1, 0) + u16(2) + hdmv(0, 1) + hdmv(0, 2)
    if bdj:  # the same interactive BD-J object everywhere
        obj = u32(2 << 30) + u16(3 << 14) + b"00000" + bytes(1)
        body = obj * 2 + u16(2) + obj * 2
    app = u32(34) + bytes([0, 6 << 4 | RATE_CODE]) + bytes(32)
    return b"INDX0200" + u32(78) + u32(0) + bytes(24) + app + u32(len(body)) + body


def movie_objects():
    objects = [[play_pl(0)],
               [play_pl_mark_from_gpr(1, 0), set_gpr(0, 0), jump_title(0)],
               [play_pl(2), jump_title(0)]]
    body = bytes(4) + u16(len(objects)) + b"".join(
        u16(0x8000) + u16(len(o)) + b"".join(o) for o in objects)
    return b"MOBJ0200" + u32(0) + bytes(28) + u32(len(body)) + body


def bdjo(xlet):
    """A BD-J object that starts the Xlet from 00000.jar."""
    def string(v):
        return (u8(len(v)) + v).ljust(len(v) + 2 & ~1, b"\0")

    terminal = b"*****" + u8(1 << 4) + bytes(4)
    cache = u8(1) + bytes(1) + u8(1) + b"00000" + b"*.*" + bytes(3)
    playlists = u32(1 << 20)  # access to all
    name = b"eng" + u8(4) + b"Menu"
    app = (u8(1) + u8(1 << 4) + u32(0x7FFF0001) + u16(0x4000) + bytes(10) +
           u16(1 << 12) + u16(1) + bytes([1, 0, 0, 0]) + u8(128) + u8(3 << 4) +
           u16(len(name)) + name + string(b"") + u16(0) + string(b"00000") + string(b"") +
           string(xlet.encode()) + string(b""))
    body = b"".join(u32(len(b)) + b for b in (terminal, cache, playlists, u8(1) + bytes(1) + app))
    return b"BDJO0200" + bytes(40) + body + u32(0) + u16(1) + b"." + bytes(1)


def menu_jar(tmp, libbluray_jar, xlet):
    here = os.path.dirname(os.path.abspath(__file__))
    source = os.path.join(here, f"{xlet}.java")
    classes, jar = os.path.join(tmp, "classes"), os.path.join(tmp, "menu.jar")
    subprocess.run(["javac", "-nowarn", "-Xlint:-options", "--release", "8", "-cp", libbluray_jar,
                    "-d", classes, source], check=True)
    if xlet == "FeatureXlet":
        for ext in ("png", "jpg", "gif"):
            ffmpeg("-f", "lavfi", "-i", "color=0xff8000:640x720[a];color=0x0040c0:640x720[b];[a][b]hstack",
                   "-frames:v", "1", *(("-loop", "-1") if ext == "gif" else ()),
                   os.path.join(classes, f"picture.{ext}"))
        shutil.copy(os.path.join(here, "../../media/Fonts/arial.ttf"), os.path.join(classes, "font.ttf"))
    with zipfile.ZipFile(jar, "w") as z:
        for name in sorted(os.listdir(classes)):
            z.write(os.path.join(classes, name), name)
    with open(jar, "rb") as f:
        return f.read()


def write(root, rel, data):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def make_iso(root, out):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if os.path.exists(out):
        os.remove(out)
    mkisofs = shutil.which("mkisofs") or shutil.which("genisoimage")
    if mkisofs:
        subprocess.run([mkisofs, "-quiet", "-udf", "-iso-level", "3", "-V", "DISCREVIVAL_BD",
                        "-o", out, root], check=True)
    else:
        subprocess.run(["hdiutil", "makehybrid", "-quiet", "-udf", "-udf-volume-name",
                        "DISCREVIVAL_BD", "-o", out, root], check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--protected", choices=["aacs", "bdplus"])
    ap.add_argument("--bdj", metavar="LIBBLURAY_JAR")
    ap.add_argument("--features", action="store_true", help="with --bdj: check BD-J features instead of a menu")
    ap.add_argument("iso", nargs="?", default="DiscRevival-BD-Test.iso")
    a = ap.parse_args()
    xlet = "FeatureXlet" if a.features else "MenuXlet"
    out = os.path.abspath(a.iso)
    size = f"size={W}x{H}:rate={FPS}"
    with tempfile.TemporaryDirectory() as tmp:
        labels = "".join(text(b, BTN_Y + i * BTN_STEP + 35) for i, b in enumerate(BUTTONS))
        boxes = "".join(f",drawbox=x={BTN_X}:y={BTN_Y + i * BTN_STEP}:w={BTN_W}:h={BTN_H}:color=gray@0.5:t=fill"
                        for i in range(len(BUTTONS)))
        ts = [os.path.join(tmp, f"{i}.m2ts") for i in range(3)]
        sup = os.path.join(tmp, "sub.sup")
        make_sup(sup, SUB_START, SUB_END)
        encode(ts[0], [(f"color=c=navy:{size}{boxes}{labels}{text('DiscRevival Blu-ray test disc', 150, 90)}", 2)])
        encode(ts[1], [(f"testsrc2={size}{text('Title 1 - Chapter 1', 900)}", 10),
                       (f"smptehdbars={size}{text('Title 1 - Chapter 2', 900)}", 10),
                       (f"rgbtestsrc={size}{text('Title 1 - Chapter 3', 900)}", 10)], AUDIO, sup)
        encode(ts[2], [(f"gradients={size}:speed=0.05{text('Title 2', 900)}", 20)], AUDIO[:1])

        video = (PID_VIDEO, H264, "")
        audio = [(PID_AUDIO + i, k, lang) for i, (k, lang) in enumerate(AUDIO)]
        clips = [(Clip(ts[0], [video, (PID_IG, IGS, "eng")], menu=True), 2, [0], 2),
                 (Clip(ts[1], [video, *audio, (PID_PG, PGS, "eng")]), 30, [0, 10, 20], 0),
                 (Clip(ts[2], [video, audio[0]]), 20, [0], 0)]

        root = os.path.join(tmp, "disc")
        if a.bdj:
            write(root, "BDMV/JAR/00000.jar", menu_jar(tmp, a.bdj, xlet))
            write(root, "BDMV/BDJO/00000.bdjo", bdjo(xlet))
        for prefix in ("BDMV", "BDMV/BACKUP"):
            write(root, f"{prefix}/index.bdmv", index_bdmv(a.bdj))
            write(root, f"{prefix}/MovieObject.bdmv", movie_objects())
            for i, (clip, seconds, marks, still) in enumerate(clips):
                write(root, f"{prefix}/PLAYLIST/{i:05}.mpls", clip.mpls(f"{i:05}", seconds, marks, still))
                write(root, f"{prefix}/CLIPINF/{i:05}.clpi", clip.clpi(seconds))
        for i, (clip, *_) in enumerate(clips):
            write(root, f"BDMV/STREAM/{i:05}.m2ts", b"".join(clip.packets))
        os.makedirs(os.path.join(root, "CERTIFICATE"))
        if a.protected:
            write(root, "AACS/Unit_Key_RO.inf", bytes(2048))
        if a.protected == "bdplus":
            write(root, "BDSVM/00000.svm", bytes(2048))

        make_iso(root, out)
    print(out)


if __name__ == "__main__":
    main()
