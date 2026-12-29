#!/usr/bin/env python3
"""Ask a Blu-ray image which regions it plays in. A disc doesn't state them, so
this starts it as a player of region A, B and C, presses Enter now and then as
if to choose Play, and looks in which regions its longest title starts.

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
ERROR, ENCRYPTED, PLAYLIST = 1, 3, 6
ENTER = 16  # from keys.h
PRESSES, PRESS_EVERY = 10, 1.5  # seconds


class Event(C.Structure):
    _fields_ = [("event", C.c_uint32), ("param", C.c_uint32)]


class TitleInfo(C.Structure):  # only its first fields
    _fields_ = [("idx", C.c_uint32), ("playlist", C.c_uint32), ("duration", C.c_uint64)]


DRAW = C.CFUNCTYPE(None, C.c_void_p, C.c_void_p)
IGNORE_DRAWING = DRAW(lambda handle, overlay: None)


def load(path):
    lib = C.CDLL(path or ctypes.util.find_library("bluray") or "libbluray.so.2")
    lib.bd_set_debug_mask(C.c_uint32(0))
    for name, result, *args in (
            ("bd_open", C.c_void_p, C.c_char_p, C.c_char_p),
            ("bd_close", None, C.c_void_p),
            ("bd_set_player_setting", C.c_int, C.c_void_p, C.c_uint32, C.c_uint32),
            ("bd_get_titles", C.c_uint32, C.c_void_p, C.c_uint8, C.c_uint32),
            ("bd_get_event", C.c_int, C.c_void_p, C.POINTER(Event)),
            ("bd_register_overlay_proc", None, C.c_void_p, C.c_void_p, DRAW),
            ("bd_play", C.c_int, C.c_void_p),
            ("bd_user_input", C.c_int, C.c_void_p, C.c_int64, C.c_uint32),
            ("bd_read_ext", C.c_int, C.c_void_p, C.c_char_p, C.c_int, C.POINTER(Event)),
            ("bd_get_playlist_info", C.POINTER(TitleInfo), C.c_void_p, C.c_uint32, C.c_uint),
            ("bd_get_title_info", C.POINTER(TitleInfo), C.c_void_p, C.c_uint32, C.c_uint),
            ("bd_free_title_info", None, C.POINTER(TitleInfo))):
        f = getattr(lib, name)
        f.restype, f.argtypes = result, args
    return lib


def play(lib, image, region):
    """What the disc shows, as [playlist, its seconds], and whether the longest title came."""
    bd = lib.bd_open(image.encode(), None)
    if not bd:
        sys.exit(f"libbluray can't open {image}")

    def seconds(playlist):
        info = lib.bd_get_playlist_info(bd, playlist, 0)
        if not info:
            return 0
        value = round(info.contents.duration / 90000)
        lib.bd_free_title_info(info)
        return value

    steps, event, buf = [], Event(), C.create_string_buffer(6144 * 32)
    try:
        lib.bd_set_player_setting(bd, REGION_CODE, region)
        longest = 0
        for title in range(lib.bd_get_titles(bd, 0, 0)):
            info = lib.bd_get_title_info(bd, title, 0)
            if info:
                longest = max(longest, round(info.contents.duration / 90000))
                lib.bd_free_title_info(info)
        lib.bd_register_overlay_proc(bd, None, IGNORE_DRAWING)  # without it, menus take no keys
        lib.bd_get_event(bd, C.byref(event))
        if not lib.bd_play(bd):
            sys.exit("the disc can't start: a Java disc without libbluray-bdj, or an encrypted one?")
        presses, pressed = 0, time.monotonic()
        while presses <= PRESSES:
            if time.monotonic() - pressed > PRESS_EVERY:
                lib.bd_user_input(bd, -1, ENTER)
                presses, pressed = presses + 1, time.monotonic()
            got = lib.bd_read_ext(bd, buf, len(buf), C.byref(event))
            if got < 0 or event.event in (ERROR, ENCRYPTED):
                break
            if event.event == PLAYLIST:
                step = [event.param, seconds(event.param)]
                if step not in steps:
                    steps.append(step)
                if step[1] >= longest * 0.9:  # there may be several cuts
                    return steps, True
            elif not got:
                time.sleep(0.01)
    finally:
        lib.bd_close(bd)
    return steps, False


def verdict(shown):
    open_in = [region for region, (_, main) in shown.items() if main]
    if open_in:
        return f"plays in region {'/'.join(open_in)}"
    if len({json.dumps(steps) for steps, _ in shown.values()}) == 1:
        return "behaves the same in every region, but its longest title didn't start"
    return "the regions differ, but its longest title didn't start in any"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", nargs="+")
    ap.add_argument("--libbluray", metavar="LIBRARY", help="use this one instead of the installed one")
    a = ap.parse_args()
    lib = load(a.libbluray)
    for image in a.image:
        shown = {name: play(lib, image, code) for name, code in REGIONS.items()}
        print(image)
        for name, (steps, _) in shown.items():
            print(f"  as region {name}: " + (", ".join(f"playlist {n:05} ({t} s)" for n, t in steps) or "nothing"))
        print(f"  {verdict(shown)}")


if __name__ == "__main__":
    main()
