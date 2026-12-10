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

## Feature cull

`cull.py` tries each step in its `STEPS` list on top of the steps that already
passed: a clean Release simulator build, then `e2e_sim.py`. A step is kept only
if all checks pass. App size, build times and verdicts go to
`<root>/results.md` and `results.json`; rerunning skips recorded steps.
