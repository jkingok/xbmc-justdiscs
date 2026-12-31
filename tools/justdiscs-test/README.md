# JustDiscs simulator tests

`e2e_sim.py` plays a self-authored DVD ISO over HTTP in the tvOS simulator and
drives the disc menu through JSON-RPC (TCP 127.0.0.1:9090, on by default).

```sh
./e2e_sim.py --app ~/justdiscs-build-sim/build/Debug-appletvsimulator/JustDiscs.app \
             --device "Apple TV 4K (4th generation)"
```

- `make-test-dvd.sh` builds `DiscRevival-Test.iso` on first run (ffmpeg,
  dvdauthor/spumux, mkisofs or macOS hdiutil): a 3-button menu (Play /
  Chapter 2 / Title 2), title 1 = 30 s in 3 chapters, title 2 = 10 s.
- `range_server.py` serves it with byte ranges and logs every request.
- Results go to `results-<timestamp>/`: `report.json` (exit code 0 = all
  checks passed), screenshots, `http.jsonl`, `kodi.log`.

## Blu-ray

`e2e_bluray.py` does the same for a Blu-ray ISO with an HDMV menu, and plays
each of the disc's audio formats. `make_test_bluray.py` authors the disc on the
first run (ffmpeg, plus mkisofs or macOS hdiutil).

JustDiscs refuses an image with an `AACS` or `BDSVM` folder, as Kodi does. discd
hides them from players. To test that, author such an image with
`--protected aacs` or `--protected bdplus`, put it in discd's `bluray` folder,
and pass its address in discd with `--url`.

Without `--app` it drives a player already running on this computer, such as a
Linux build. That player needs "Blu-ray playback mode" set to "Show Blu-ray
menu", which is the default on tvOS and iOS only.

A depends prefix built before Blu-ray was enabled needs libxml2 and a new
FFmpeg: run `make -C tools/depends/target libxml2`, then configure once with
`-DENABLE_INTERNAL_FFMPEG=ON`.

BD-J menus need a Java VM, which `tools/depends/target/openjdk` builds for iOS
and tvOS. Without one, Kodi plays the longest title of such a disc instead. To
test BD-J, author
the same disc with a Java menu (`MenuXlet.java`) and pass it with `--iso`:

```sh
./make_test_bluray.py --bdj PATH/libbluray-j2se-<version>.jar bdj.iso
```

With `--features` as well, the disc runs `FeatureXlet.java` instead: it tries
what commercial menus use, shows the results, and logs them as `BDJ-CHECK`
lines in the player's debug log.

On a computer the player needs both libbluray jars (`LIBBLURAY_CP`), a Java VM
(`JAVA_HOME`), and a libbluray built with FreeType.

`scan_bdj.py` reads the Java code on Blu-ray ISOs, or on folders that hold
`BDMV`, without running it. It lists the classes and functions that our Java or
libbluray lacks, and those that libbluray hasn't fully implemented. Describe
the Java runtime once, then scan any number of discs:

```sh
jimage extract --dir classes JDK/lib/modules
./scan_bdj.py --profile java27.json.gz --build classes \
  --modules java.base,java.datatransfer,java.desktop,java.logging,java.prefs,java.rmi,java.xml \
  --jar libbluray-j2se-<version>.jar --jar libbluray-awt-j2se-<version>.jar
./scan_bdj.py --profile java27.json.gz --json report.json /path/to/*.iso
```

It can't see calls whose names are built at run time, or code that a disc
downloads.

## Feature cull

`cull.py` tries each step in its `STEPS` list on top of the steps that already
passed: a clean Release simulator build, then `e2e_sim.py`. A step is kept only
if all checks pass. App size, build times and verdicts go to
`<root>/results.md` and `results.json`; rerunning skips recorded steps.

`probe_region.py Film.iso` finds a Blu-ray's regions, because a disc doesn't
state them: it starts the image as a player of region A, B and C, presses Enter,
and looks where the longest title starts. It only uses libbluray, plus a Java
runtime for discs with Java menus.
