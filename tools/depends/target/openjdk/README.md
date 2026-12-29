OpenJDK as a static library for iOS and tvOS, so that Blu-rays with Java
(BD-J) menus work. It needs an Apple silicon Mac.

- `001-ios-port.patch` and `002-ios-in-process.patch` are `openjdk-mobile.patch`
  and `inprocess.patch` of
  https://github.com/NucleusFramework/openjdk-mobile, commit
  3419b7a39841edbccdf58ba0a301340d76e73f6d.
- `003-ios-desktop.patch` adds `java.desktop` without a window system:
  libbluray draws menus into an image.
- `004-zero-apple-arguments.patch` fixes native calls with more than eight
  arguments. OpenJDK has the bug too.
- `005-tvos.patch` makes starting a process fail, as tvOS has no calls for it.

`package.sh` merges the static libraries into `libjava-all.a` and packs the
classes into one image. `../../native/temurin` is the JDK that all this is built
with, and that builds libbluray's jars.

To move to a newer OpenJDK, change `OPENJDK-VERSION` and refresh the patches.
`native/temurin` must have the same feature release.
