#!/bin/bash
# Installs what build-android.sh needs: the Android SDK and NDK, and on Ubuntu (x86-64) packages,
# or on a Mac with Apple silicon a JDK. On the Mac nothing goes outside ~/android-tools.
set -euo pipefail

TOOLS=$HOME/android-tools
NDK_VERSION=28.2.13676358
# The newest one is on https://developer.android.com/studio#command-line-tools-only
CMDLINE_TOOLS_VERSION=15859902

fail() { echo "Error: $*" >&2; exit 1; }

case $(uname -s) in
  Linux)
    SDK=${ANDROID_SDK:-$TOOLS/android-sdk-linux}
    PLATFORM=linux
    SUDO=
    [ "$(id -u)" = 0 ] || SUDO=sudo
    $SUDO apt-get update
    # libcups2-dev: OpenJDK wants the headers. flex: some dependencies.
    $SUDO apt-get install -y autoconf automake bison build-essential curl flex gawk git gperf \
      lib32stdc++6 lib32z1 lib32z1-dev libcups2-dev libcurl4-openssl-dev openjdk-21-jdk-headless \
      unzip zip zlib1g-dev
    ;;
  Darwin)
    SDK=${ANDROID_SDK:-$TOOLS/android-sdk-macosx}
    PLATFORM=mac_arm64
    [ "$(uname -m)" = arm64 ] || fail "this needs a Mac with Apple silicon"
    # The build tools are compiled with Xcode, and OpenJDK takes the headers of CUPS from its macOS SDK
    case ${DEVELOPER_DIR:-$(xcode-select -p)} in
      */CommandLineTools*) export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer ;;
    esac
    xcodebuild -version >/dev/null || fail "install Xcode, and open it once to accept its licence"
    # Gradle runs with this one. Java for the disc menus comes with the libraries.
    JAVA_HOME=$TOOLS/jdk-21/Contents/Home
    if [ ! -x "$JAVA_HOME/bin/java" ]; then
      ARCHIVE=$(mktemp)
      curl -fL -o "$ARCHIVE" \
        https://api.adoptium.net/v3/binary/latest/21/ga/mac/aarch64/jdk/hotspot/normal/eclipse
      mkdir -p "$TOOLS/jdk-21"
      tar -xzf "$ARCHIVE" -C "$TOOLS/jdk-21" --strip-components 1
      rm "$ARCHIVE"
    fi
    export JAVA_HOME PATH="$JAVA_HOME/bin:$PATH"
    ;;
  *) fail "this runs on Ubuntu and macOS" ;;
esac

if [ ! -x "$SDK/cmdline-tools/bin/android" ]; then
  mkdir -p "$SDK"
  ARCHIVE=$(mktemp)
  curl -fL -o "$ARCHIVE" \
    "https://dl.google.com/android/repository/commandlinetools-$PLATFORM-${CMDLINE_TOOLS_VERSION}_latest.zip"
  unzip -q -o "$ARCHIVE" -d "$SDK"
  rm "$ARCHIVE"
fi
"$SDK/cmdline-tools/bin/android" sdk install platform-tools "platforms;android-37.0" \
  "build-tools;37.0.0" "ndk;$NDK_VERSION" --sdk="$SDK"
echo "The Android SDK is in $SDK"
