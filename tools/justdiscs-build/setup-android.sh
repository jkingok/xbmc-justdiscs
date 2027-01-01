#!/bin/bash
# Installs what build-android.sh needs on Ubuntu (x86-64): packages, the Android SDK and NDK.
set -euo pipefail

SDK=${ANDROID_SDK:-$HOME/android-tools/android-sdk-linux}
NDK_VERSION=28.2.13676358
# The newest one is on https://developer.android.com/studio#command-line-tools-only
CMDLINE_TOOLS=commandlinetools-linux-15859902_latest.zip

SUDO=
[ "$(id -u)" = 0 ] || SUDO=sudo
$SUDO apt-get update
# libcups2-dev: OpenJDK wants the headers. flex: some dependencies.
$SUDO apt-get install -y autoconf automake bison build-essential curl flex gawk git gperf \
  lib32stdc++6 lib32z1 lib32z1-dev libcups2-dev libcurl4-openssl-dev openjdk-21-jdk-headless \
  unzip zip zlib1g-dev

if [ ! -d "$SDK/cmdline-tools" ]; then
  mkdir -p "$SDK"
  ZIP=$(mktemp)
  curl -fL -o "$ZIP" "https://dl.google.com/android/repository/$CMDLINE_TOOLS"
  unzip -q "$ZIP" -d "$SDK"
  rm "$ZIP"
fi
"$SDK/cmdline-tools/bin/android" sdk install platform-tools "platforms;android-37.0" \
  "build-tools;37.0.0" "ndk;$NDK_VERSION" --sdk="$SDK"
echo "The Android SDK is in $SDK"
