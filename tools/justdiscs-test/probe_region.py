#!/usr/bin/env python3
"""Ask a Blu-ray image which regions it plays in. A disc doesn't state them, so
this starts it as a player of region A, B and C and compares what it shows.

Needs libbluray (Ubuntu: apt install libbluray2 libbluray-bdj; the second one
is for discs with Java menus)."""

import argparse
import ctypes as C
import ctypes.util
import json
import sys
import time

REGIONS = {"A": 1, "B": 2, "C": 4}
REGION_CODE = 20  # enum values from bluray.h
ERROR, ENCRYPTED, PLAYLIST, STILL_TIME, IDLE = 1, 3, 6, 26, 28


class Event(C.Structure):
    _fields_ = [("event", C.c_uint32), ("param", C.c_uint32)]


class TitleInfo(C.Structure):  # only its first fields
    _fields_ = [("idx", C.c_uint32), ("playlist", C.c_uint32), ("duration", C.c_uint64)]


def load(path):
    lib = C.CDLL(path or ctypes.util.find_library("bluray") or "libbluray.so.2")
    lib.bd_set_debug_mask(C.c_uint32(0))
    for name, result, *args in (
            ("bd_open", C.c_void_p, C.c_char_p, C.c_char_p),
            ("bd_close", None, C.c_void_p),
            ("bd_set_player_setting", C.c_int, C.c_void_p, C.c_uint32, C.c_uint32),
            ("bd_get_titles", C.c_uint32, C.c_void_p, C.c_uint8, C.c_uint32),
            ("bd_get_event", C.c_int, C.c_void_p, C.POINTER(Event)),
            ("bd_play", C.c_int, C.c_void_p),
            ("bd_read_ext", C.c_int, C.c_void_p, C.c_char_p, C.c_int, C.POINTER(Event)),
            ("bd_get_playlist_info", C.POINTER(TitleInfo), C.c_void_p, C.c_uint32, C.c_uint),
            ("bd_free_title_info", None, C.POINTER(TitleInfo))):
        f = getattr(lib, name)
        f.restype, f.argtypes = result, args
    return lib


def play(lib, image, region, seconds):
    """What the disc does by itself: [playlist, its seconds]."""
    bd = lib.bd_open(image.encode(), None)
    if not bd:
        sys.exit(f"libbluray can't open {image}")
    steps, event, buf, empty = [], Event(), C.create_string_buffer(6144 * 32), 0
    try:
        lib.bd_set_player_setting(bd, REGION_CODE, region)
        lib.bd_get_titles(bd, 0, 0)
        lib.bd_get_event(bd, C.byref(event))
        if not lib.bd_play(bd):
            sys.exit("the disc can't start: a Java disc without libbluray-bdj, or an encrypted one?")
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            got = lib.bd_read_ext(bd, buf, len(buf), C.byref(event))
            empty = 0 if got or event.event else empty + 1
            if empty > 100:  # the disc's program is over
                break
            if got < 0 or event.event in (ERROR, ENCRYPTED):
                steps.append("error")
                break
            if event.event == PLAYLIST:
                info = lib.bd_get_playlist_info(bd, event.param, 0)
                step = [event.param, round(info.contents.duration / 90000) if info else 0]
                if info:
                    lib.bd_free_title_info(info)
                if step in steps:  # it goes round in circles
                    break
                steps.append(step)
            elif event.event == STILL_TIME:
                break
            elif event.event == IDLE:
                time.sleep(0.02)
    finally:
        lib.bd_close(bd)
    return steps


def verdict(shown):
    groups = {}
    for region, steps in shown.items():
        groups.setdefault(json.dumps(steps), []).append(region)
    if len(groups) == 1:
        return "the same in every region"
    odd = [regions[0] for regions in groups.values() if len(regions) == 1]
    if len(groups) == 2:
        return (f"region {odd[0]} differs from the others: probably a region {odd[0]} disc, "
                f"unless it refuses only {odd[0]}")
    return "different in each region"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", nargs="+")
    ap.add_argument("--seconds", type=float, default=15, help="at most this long for each region (default 15)")
    ap.add_argument("--libbluray", metavar="LIBRARY", help="use this one instead of the installed one")
    a = ap.parse_args()
    lib = load(a.libbluray)
    for image in a.image:
        shown = {name: play(lib, image, code, a.seconds) for name, code in REGIONS.items()}
        print(image)
        for name, steps in shown.items():
            print(f"  as region {name}: " + (", ".join(
                s if isinstance(s, str) else f"playlist {s[0]:05} ({s[1]} s)" for s in steps) or "nothing"))
        print(f"  {verdict(shown)}")


if __name__ == "__main__":
    main()
