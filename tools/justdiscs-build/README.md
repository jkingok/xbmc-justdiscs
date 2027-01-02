# Building JustDiscs and plain Kodi

From an empty computer to an app on a device. The same scripts build both, because they
build whatever checkout they're pointed at:

| | Branch | What it is |
|---|---|---|
| **Kodi** | `master` | a clean copy of Kodi's own `master`. Nothing of ours is ever merged there |
| **JustDiscs** | `justdiscs` | Kodi plus our changes. Pull requests go here |

| Build on | For | Script |
|---|---|---|
| Ubuntu 24.04, x86-64, or a Mac with Apple silicon and Xcode | Android and Android TV | `setup-android.sh` once, then `build-android.sh` |
| Mac with Apple silicon and Xcode | Apple TV, iPhone, iPad, and their simulators | `build-apple.sh`, then `sign-apple.sh` |

**Both can be on the same device,** as each has its own ID, settings and data:

| | Android | Apple TV | iPhone and iPad |
|---|---|---|---|
| JustDiscs | `au.id.jking.justdiscs` | `au.id.jking.justdiscs-tvos` | `au.id.jking.justdiscs-ios` |
| Kodi | `au.id.jking.kodi` | `au.id.jking.kodi-tvos` | `au.id.jking.kodi-ios` |

Kodi's own ID is `org.xbmc.kodi`, which these scripts replace. It's Team Kodi's, so Apple may refuse it for another
team, and on Android it would clash with Kodi from the Play Store. `--id` sets another one. An app with a new ID
starts with empty settings. JustDiscs' web server is on port 8080, so give Kodi's another port if you turn it on.

`discd`, the other half, is in the repository `discrevival-internal`, with its own `docs/building.md`.

## Get the source

```sh
git clone -b justdiscs https://github.com/jkingok/xbmc-justdiscs
cd xbmc-justdiscs
git worktree add ../kodi origin/master     # only for plain Kodi, which doesn't have these scripts
```

Use folder names without spaces. Give each checkout one platform at a time: the libraries are
compiled inside `tools/depends`, and switching platform configures it again.

Everything else goes to `~/kodi-builds/<name of the checkout>`: `depends` has the libraries, `build-…`
the app's build folder, and the finished package is beside them. Downloads are shared in
`~/kodi-builds/tarballs`. `--work DIR` and `TARBALLS=DIR` change that. To start from nothing, delete that
folder **and** run `git clean -xdf tools/depends` in the checkout: `make` notes there what it has
installed, and wouldn't install it again.

## Android

```sh
tools/justdiscs-build/setup-android.sh                                    # once
tools/justdiscs-build/build-android.sh --abi arm                          # JustDiscs, for TV boxes
tools/justdiscs-build/build-android.sh --abi arm64                        # JustDiscs, for phones and tablets
tools/justdiscs-build/build-android.sh --abi x86_64                       # JustDiscs, for Intel and AMD Chromebooks
tools/justdiscs-build/build-android.sh --abi arm --source ../kodi         # plain Kodi
adb install -r ~/kodi-builds/xbmc-justdiscs/JustDiscs-Android-armeabi-v7a.apk
```

`--abi arm` is for 32-bit systems, such as the Chromecast with Google TV and the Google TV Streamer.
`--abi arm64` is for 64-bit ones, which nearly all phones and tablets are[^chromebook]. All need Android 7 or
later. To install on a TV, turn on USB or network debugging in its developer options, and run
`adb connect <address>` first.

**On a phone or tablet,** the app is the same one as on a TV: it's in the normal app list, can be used by
touch, and always runs in landscape.

**Known problem: Blu-rays with Java menus can't be used by touch.** Kodi passes no touch or mouse to those menus. Until
JustDiscs has an on-screen remote or touch there, phones and tablets, iPhone and iPad too, need a Bluetooth remote or
keyboard. The rest of the app has Kodi's touch controls, which weren't tried on a real device. TVs and
Chromebooks are fine, with their remote and keyboard.

To install it, either:

- turn on USB debugging (Settings > About > tap the build number seven times, then Developer options),
  connect the cable, accept the computer on the device, and run
  `adb install -r ~/kodi-builds/xbmc-justdiscs/JustDiscs-Android-arm64-v8a.apk`, or
- copy the APK to the device, open it there, and allow that app to install unknown apps.

`adb` is in the SDK's `platform-tools`. If a device refuses the APK with `INSTALL_FAILED_NO_MATCHING_ABIS`, it
needs another one. `adb shell getprop ro.product.cpu.abilist` lists what it takes.

[^chromebook]: **Chromebooks with an Intel or AMD processor** need `--abi x86_64`, which is a full package with Java
    disc menus. No real Chromebook has tried it. Kodi
    [doesn't maintain](../../docs/README.Android.md) Android on x86-64, so a new version of it may break there first.
    The ARM packages are the wrong ones there: ChromeOS can translate ARM apps, but slowly, and 64-bit ones
    [not on all Chromebooks](https://developer.android.com/develop/devices/chromeos/learn/device-support).
    Chromebooks with an ARM processor take the same packages as tablets.

On a Mac, have 20 GB free. `setup-android.sh` needs Xcode, and nothing from Homebrew. It puts a JDK 21 and the SDK in
`~/android-tools` (`jdk-21` and `android-sdk-macosx`), and accepts Google's SDK licence as it does on Ubuntu.
`JAVA_HOME` and `ANDROID_SDK` change which ones are used.

**The signing key matters.** Android only updates an installed app if the new one has the same
key. JustDiscs so far was signed with one `debug.keystore`, which isn't in this repository.
Keep a copy of it, and pass it with `--keystore FILE`, or put it at `~/.android/debug.keystore`.
Without it, the script makes a new key, and you have to uninstall JustDiscs before the new one
installs, which deletes its settings. The passwords are Android's usual `android`. For another
kind of key, set `KODI_ANDROID_STORE_PASSWORD`, `KODI_ANDROID_KEY_ALIAS` and `KODI_ANDROID_KEY_PASSWORD`.

Times and what was tested are [below](#what-was-tested).

## Apple TV, iPhone and iPad

JustDiscs was last built with Xcode 27.2. It needs nothing from Homebrew. Open Xcode once to accept the licence and add the
tvOS or iOS platform. Have 20 GB free.

There are two ways to get a signed app. **On the Mac that has your Apple account**, let Xcode sign it:

```sh
tools/justdiscs-build/build-apple.sh tvos --team TEAMID
```

Or add `--project`, open `~/kodi-builds/xbmc-justdiscs/build-tvos/kodi.xcodeproj`, choose the scheme `justdiscs`
and your device, and press Run. The team ID is on developer.apple.com under Membership. It has to be there when
the project is made: added later in Xcode, the files inside the app aren't signed.

**On any other Mac**, such as a virtual one, make an unsigned package and sign it on yours:

```sh
tools/justdiscs-build/build-apple.sh tvos        # or ios
# copy JustDiscs-AppleTV-unsigned.zip over, unzip it, and in its folder:
security find-identity -v -p codesigning
ls -t ~/Library/Developer/Xcode/UserData/Provisioning\ Profiles
./sign.sh "Apple Development: NAME (ID)" "$HOME/Library/Developer/Xcode/UserData/Provisioning Profiles/FILE.mobileprovision"
```

**For iPhone and iPad** write `ios` instead of `tvos`. One build is for both. These names change with it:

| Apple TV | iPhone and iPad |
|---|---|
| `build-tvos/kodi.xcodeproj` | `build-ios/kodi.xcodeproj` |
| `JustDiscs-AppleTV-unsigned.zip` | `JustDiscs-iOS-unsigned.zip` |
| `au.id.jking.justdiscs-tvos` | `au.id.jking.justdiscs-ios` |

The first build after switching a checkout between the two has to be without `--app-only`.

`~` doesn't work inside quotes, so write `$HOME`. If there's no profile yet, let Xcode make one: create an
empty tvOS app, set your team, set the bundle identifier to `au.id.jking.justdiscs-tvos` (`-ios` for iOS),
and run it on the device once. `sign.sh` stops if the profile has expired or is for another app or platform.

**Install it:**

1. On an iPhone or iPad, connect the cable, trust the Mac, and turn on Developer Mode in Settings >
   Privacy & Security. On the Apple TV, open Settings > Remotes and Devices > Remote App and Devices. In
   Xcode, open Window > Devices and Simulators, choose the Apple TV and type the code that it shows.
2. Drag the app onto the list of installed apps there, or run:

```sh
xcrun devicectl list devices
xcrun devicectl device install app --device "APPLE TV NAME" JustDiscs.app
```

With a paid account the app runs for a year, and with a free one for 7 days. Then sign and install it again.
The first start asks for a password. discd needs the same one, as `KODI_PASSWORD` in `/etc/discd/env`.

**Plain Kodi on Apple devices** takes the same commands, with `--source ../kodi`. Kodi can't do everything by itself that
Xcode 27 and signing need, so `build-apple.sh` first applies these patches to that checkout. They have nothing of
JustDiscs' disc features, and JustDiscs doesn't need them.

| [`kodi-patches`](kodi-patches) | What |
|---|---|
| `001-minimum-version` | raises the oldest iOS and tvOS from 12 to 15, as Xcode 27 refuses 12 |
| `002-tvos-uiscene`, `003-ios-uiscene` | the UIScene life cycle. Without it, apps made with Xcode 27 stop when they start. On iOS, moving the picture to an external display isn't adapted to it |
| `004-topshelf-optional` | lets the Apple TV app go without its Top Shelf extension, and keeps the extension's profile, which Kodi's own script deletes |

The patches stay in the checkout as local changes, and running the script again doesn't apply them twice. Before you
update it, undo them with `git -C ../kodi checkout .`, which drops **all** local changes there. If a patch doesn't fit a
newer Kodi, look whether Kodi has that change now, and then delete the patch.

**Kodi's Top Shelf** is a small app inside the app. It needs a profile of its own, for
`au.id.jking.kodi-tvos.topshelf`, and both need the App Group `group.au.id.jking.kodi-tvos`.

| | With one profile, no Top Shelf | With the Top Shelf |
|---|---|---|
| `sign.sh` | give it the app's profile. It takes the extension out | give it the app's profile, then the extension's |
| Xcode signs, `--team TEAMID` | add `--no-topshelf` | nothing to add |

To get both profiles for `sign.sh`, let Xcode make an empty tvOS app with a TV Top Shelf extension, with these two IDs
and the App Group on both, and run it on the device once.

### Simulator

```sh
tools/justdiscs-build/build-apple.sh tvos-simulator
```

[`tools/justdiscs-test`](../justdiscs-test/README.md) plays test discs in it. Don't start a simulator while a
build is running on a small machine.

## After a change

Run the same command with `--app-only`. It skips the libraries, and only compiles what changed.
Without it, `make` looks at every library, and rebuilds those with changed recipes.

| You changed | Then |
|---|---|
| Kodi's code, the skin, keymaps or settings | `--app-only` |
| libbluray: its version or a patch | `--app-only --bluray` |
| OpenJDK, or another library that's listed as `DEPENDS` in `tools/depends/target/Makefile` | `make -C tools/depends/target/<library> distclean`, then without `--app-only` |
| a library that only CMake builds, such as libdvdnav, libdvdread or libass | in `depends/<platform>`, delete its `.a` from `lib` and its `.pc` from `lib/pkgconfig`, and delete `build-…`. Then `--app-only` |
| FFmpeg's options in `JustDiscs.cmake` | `CMAKE_EXTRA_ARGUMENTS=-DENABLE_INTERNAL_FFMPEG=ON`, once |
| curl's options there | `CMAKE_EXTRA_ARGUMENTS=-DENABLE_INTERNAL_CURL=ON`, once |
| the branch | delete `build-…`, so that no files of the old one stay in the app |

The first `--app-only` after a build from nothing, and each `--bluray`, compile most of the app again: about 5
minutes on a fast Mac, and 15 with 4 cores. So does switching the checkout to another commit and back. The work folder can't be moved,
because its path is in its files. After a move, [start from nothing](#get-the-source). Rebuilding for
Apple TV needs about 7 GB free, even after a small change.

## What JustDiscs changes in the libraries

It's all in the source, so a normal build applies it. There's nothing to patch by hand.

| Where | What |
|---|---|
| [`cmake/scripts/common/JustDiscs.cmake`](../../cmake/scripts/common/JustDiscs.cmake) | what's left out (Python, SMB, NFS, CSS and more), and FFmpeg cut down to what discs need |
| `tools/depends/target/libbluray/005…013` | libbluray's Java menus on current Java, inside the app, faster, and bug fixes |
| `tools/depends/native/temurin` | a ready-made JDK that compiles the next two |
| [`tools/depends/target/openjdk`](../depends/target/openjdk/README.md) | the Java that runs disc menus, with its patches explained |
| `tools/depends/target/Makefile`, `native/Makefile` | which libraries are built. `JUSTDISCS_PYTHON=yes` brings Python back |

On Apple devices Java is the slow "Zero" interpreter, linked into the app, because apps there may not
generate code. On Android it's the normal one, as `.so` files.

**To update libbluray or OpenJDK,** change `LIBBLURAY-VERSION` or `OPENJDK-VERSION`, then build only that
library until all patches apply, and refresh those that don't: `--app-only --bluray` for libbluray, and
`make -C tools/depends/target/openjdk distclean all` for OpenJDK. CMake builds libbluray, and not `make` in depends. So a new patch of it must be listed in
`cmake/modules/FindBluray.cmake`, and in the library's `Makefile` too, so that both stay the same.
`native/temurin` must be the same Java release as `target/openjdk`.

## Update Kodi

`master` is only ever updated from Kodi, with GitHub's **Sync fork** button. Then bring it into JustDiscs:

```sh
git fetch origin
git switch -c update-kodi origin/justdiscs
git merge origin/master        # solve the conflicts, build, and open a pull request into justdiscs
```

Newer versions of Kodi can change the video database so that older ones can't read it, so don't go back.
On the move to Kodi's next release: JustDiscs is based on version 23's development, so follow 23's branch
when Kodi makes one, and not 22 ("Piers").

## When it goes wrong

| What you see | Why, and what to do |
|---|---|
| `make` stops in a library | Run the script again with `--jobs 1`: the last lines then are the real error. To start that library afresh, `make -C tools/depends/target/<library> distclean` |
| Android: OpenJDK's `configure` stops | It needs the headers of CUPS (`libcups2-dev` on Ubuntu, Xcode's macOS SDK on a Mac), and a Java that prints nothing extra. The script unsets `JAVA_TOOL_OPTIONS` for this |
| Android: Gradle gets `429` from Maven Central | `--maven-mirror` uses Google's copy |
| Android: `guid.hpp` or `newGuid` errors after CMake ran again | CMake forgets `GUID_ANDROID` once crossguid is installed. The script puts it into the installed header |
| Android: the APK still has old code | `make apk/fast` by hand only packs. Use `make`, then `make apk`, as the script does |
| Android: won't install, `INSTALL_FAILED_UPDATE_INCOMPATIBLE` | It was signed with [another key](#android) |
| Android: the app stops at the start with "cannot locate symbol" | Android resolves every symbol when it loads a library. Check the new library's with `llvm-nm -D --undefined-only` |
| Android: `fmt` fails with `GEN=Ninja` | Use the normal Makefiles |
| Apple: a library from Homebrew, or `pcre2` for macOS, when linking | Something else is in `PATH`. The script sets it to the system's. Don't add depends' `native/bin` either |
| Apple: `xcodebuild requires Xcode` | `xcode-select` points at the Command Line Tools. The script uses `/Applications/Xcode.app` then, or set `DEVELOPER_DIR` |
| Apple: "Java isn't in the app" | libbluray was built before Java was there. Use `--app-only --bluray` |
| Apple: `rsync … lib/python/ … No such file` in the log | Harmless: JustDiscs has no Python |
| Apple: Java menus are slow | The libraries were built for debugging. The scripts pass `--disable-debug` |
| "libbluray was built without its jars" | As "Java isn't in the app" |
| The disk fills up | `tools/depends/target/*/*-target-*` can go, if you then use `--app-only` |

Don't run `git add -A` after a build without looking at `git status`.

## What was tested

1 January 2027, with these scripts unless it says otherwise:

| | From nothing | Result |
|---|---|---|
| JustDiscs, Android 32-bit | yes, in a cloud container with 4 cores: 27 minutes | the same files and signing key as the package before it. This one wasn't started |
| JustDiscs, Android 64-bit (phones, tablets) | its libraries and the app, yes, in the cloud on 2 January: under an hour, with other work running. Java and the app again with the changes for the Mac | makes a signed package, the same files both times. Not installed or started |
| Kodi, Android 64-bit | yes, the same way, but it was interrupted once and carried on | makes a signed package. It was not started |
| JustDiscs, Android 32-bit, on a Mac (2 January, macOS 27.2, Xcode 27.2, 8 cores) | `setup-android.sh` yes. The build in steps, as two recipes needed fixes on the way: about 21 minutes together | makes a signed package with Java in it, and every symbol its libraries need is there. Not installed or started |
| JustDiscs, Android 64-bit (phones, tablets), on the same Mac | its libraries yes, after the 32-bit build. The disk filled up while packing, and `--app-only` finished it: 19 minutes together | the same. Not installed or started on a phone or tablet |
| Kodi for Android on a Mac, `--bluray` and `--maven-mirror` there | no | not tried |
| JustDiscs, Android x86-64 (Intel and AMD) | yes, its libraries and the app, in the cloud on 2 January: about 55 minutes, with other work running | starts in an emulated Android 7 on x86-64. A test Blu-ray with a Java menu plays from it, with AC-3, PCM, TrueHD and DTS sound. Not tried on a Chromebook, or built on a Mac |
| Kodi, Android 64-bit, with its own ID (2 January) | no: with the libraries of 1 January | makes a signed package with the ID `au.id.jking.kodi`. Not installed or started |
| JustDiscs, Apple TV | no: with the libraries of an earlier build, Xcode 27.2, macOS 27.2 | builds, and makes the package, also with `--bluray`. `sign.sh` was tried without a real certificate |
| JustDiscs, iPhone and iPad | not with this script. With the same commands by hand on 30 December: 20 minutes, 8 cores | works in the simulator |
| `--team` and `--project` | no | not tried |
| Kodi with its patches, Apple TV (2 January, Xcode 27.2, macOS 27.2, 8 cores) | yes, for the device and the simulator: about 22 minutes each. They filled the disk from 15 GB free, so finished library builds were deleted on the way | the simulator app starts, comes back from the background, scans and plays a film, also opened with a Top Shelf address. It doesn't crash if the App Group is missing. `sign.sh` signs the device package with one and with two made-up profiles, and `--no-topshelf` works. Nothing ran on a real Apple TV |
| Kodi with its patches, iPhone and iPad | yes, for the simulator: 22 minutes | starts on both in full-screen landscape, and comes back from the background. Touch, playback and a build for the device weren't tried |
