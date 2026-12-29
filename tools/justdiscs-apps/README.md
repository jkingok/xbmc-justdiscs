# Programs on a Blu-ray disc

Blu-ray discs can carry Java programs (BD-J). JustDiscs runs them, so an ISO
is also a small app that needs no installation. `make_disc_app.py` turns Java
source into such an ISO:

```sh
./make_disc_app.py --jar PATH/libbluray-j2se-<version>.jar Hello.java
./make_disc_app.py --jar PATH/libbluray-j2se-<version>.jar WordWheel
```

It needs a JDK (`JAVA_HOME`, or `javac` on the `PATH`), ffmpeg with libx264,
and mkisofs or macOS's hdiutil. The disc is written by `make_test_bluray.py`
in `../justdiscs-test`.

- `Hello.java` is the smallest useful program: text, arrow keys and Enter.
- `WordWheel` is a word puzzle for one to three players. Its puzzles are lines
  of `category|PHRASE` in `puzzles.txt`: capital letters and spaces, and at
  most four rows of 14 when wrapped at the spaces.

## What to know when writing one

- The screen is 1920x1080, drawn with `java.awt.Graphics` over a video. There
  is no Swing, and there are no AWT widgets.
- Rely on the arrow keys and Enter only.
- iOS and tvOS allow no JIT, so Java is slow there. Filling rectangles and
  copying pictures are native and fast; avoid loops over pixels. Repaint only
  what changes.
- Call `Toolkit.getDefaultToolkit().sync()` after drawing a frame. Otherwise
  libbluray waits for a pause in the drawing before it updates the screen.
- The programs are compiled for Java 8 and aren't signed. Blu-ray players in
  the shops have a much older Java, so these discs aren't meant for them.
