OpenJDK as a static library for iOS and tvOS, and as shared libraries for
Android, so that Blu-rays with Java (BD-J) menus work. The former needs an Apple
silicon Mac, the latter that or x86-64 Linux with the headers of CUPS (`libcups2-dev`).

- `001-ios-port.patch` and `002-ios-in-process.patch` are `openjdk-mobile.patch`
  and `inprocess.patch` of
  https://github.com/NucleusFramework/openjdk-mobile, commit
  3419b7a39841edbccdf58ba0a301340d76e73f6d.
- `003-ios-desktop.patch` adds `java.desktop` without a window system:
  libbluray draws menus into an image.
- `004-zero-apple-arguments.patch` fixes native calls with more than eight
  arguments. OpenJDK has the bug too.
- `005-tvos.patch` makes starting a process fail, as tvOS has no calls for it.
- `006-android.patch` is the only one for Android. It adapts OpenJDK to Android's
  libc and to clang on 32-bit ARM, and does `java.desktop` as on iOS. It also
  fixes `Math.sqrt`, `Math.sin` and the like with the `softfp` ABI: the
  interpreter looked for their results in the wrong registers.
  On 64-bit ARM it finds the current thread in C++, as Android has no ELF TLS
  before API 29. x86-64 needs nothing of its own.

`package-android.sh` packs the classes into one image, and makes a folder for
`java.home` and one for the libraries.

`package.sh` merges the static libraries into `libjava-all.a` and packs the
classes into one image. `../../native/temurin` is the JDK that all this is built
with, and that builds libbluray's jars.

To move to a newer OpenJDK, change `OPENJDK-VERSION` and refresh the patches.
`native/temurin` must have the same feature release.
