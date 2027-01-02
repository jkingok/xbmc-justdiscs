#!/bin/bash
# Builds JustDiscs or plain Kodi for Android, from nothing to a signed APK, on Ubuntu (x86-64)
# or a Mac with Apple silicon.
# It builds whatever the source folder holds. See README.md.
set -euo pipefail

case $(uname -s) in
  Darwin) DEFAULT_SDK=$HOME/android-tools/android-sdk-macosx ;;
  *) DEFAULT_SDK=$HOME/android-tools/android-sdk-linux ;;
esac

usage() {
  cat <<USAGE
Usage: $(basename "$0") [options]
  --abi arm|arm64|x86_64
                        32-bit (Chromecast, Google TV Streamer), 64-bit, or Intel and AMD [arm]
  --source DIR          checkout to build [the one this script is in]
  --id ID               the app's ID [the source's, or au.id.jking.kodi for plain Kodi]
  --work DIR            where libraries, build and APK go [~/kodi-builds/<name of source>]
  --sdk DIR             Android SDK [\$ANDROID_SDK or $DEFAULT_SDK]
  --keystore FILE       signing key [~/.android/debug.keystore, made if it's missing]
  --maven-mirror        take Gradle's downloads from Google's copy of Maven Central
  --app-only            don't look at the libraries again
  --bluray              build libbluray again, after a change to it or its patches
  --jobs N              [number of CPUs]
USAGE
}

ABI=arm
SOURCE=$(cd "$(dirname "$0")/../.." && pwd)
WORK=''
ID=''
SDK=${ANDROID_SDK:-$DEFAULT_SDK}
KEYSTORE=$HOME/.android/debug.keystore
MAVEN_MIRROR=''
APP_ONLY=''
BLURAY=''
JOBS=$(getconf _NPROCESSORS_ONLN)
while [ $# -gt 0 ]; do
  case $1 in
    --abi) ABI=$2; shift 2 ;;
    --source) SOURCE=$(cd "$2" && pwd); shift 2 ;;
    --work) WORK=$2; shift 2 ;;
    --id) ID=$2; shift 2 ;;
    --sdk) SDK=$2; shift 2 ;;
    --keystore) KEYSTORE=$2; shift 2 ;;
    --maven-mirror) MAVEN_MIRROR=yes; shift ;;
    --app-only) APP_ONLY=yes; shift ;;
    --bluray) BLURAY=yes; shift ;;
    --jobs) JOBS=$2; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done
case $ABI in
  arm) HOST=arm-linux-androideabi CPU=armeabi-v7a ;;
  arm64) HOST=aarch64-linux-android CPU=arm64-v8a ;;
  x86_64) HOST=x86_64-linux-android CPU=x86_64 ;;
  *) usage >&2; exit 2 ;;
esac

if [ "$(uname -s)" = Darwin ]; then
  [ "$(uname -m)" = arm64 ] || { echo "This needs a Mac with Apple silicon." >&2; exit 1; }
  # macOS's own java only says that there is none
  export JAVA_HOME=${JAVA_HOME:-$HOME/android-tools/jdk-21/Contents/Home}
  [ -x "$JAVA_HOME/bin/keytool" ] || { echo "No JDK in $JAVA_HOME. Run setup-android.sh first." >&2; exit 1; }
  # Homebrew's libraries and the Command Line Tools would otherwise end up in the build
  export PATH=$JAVA_HOME/bin:/usr/bin:/bin:/usr/sbin:/sbin
  case ${DEVELOPER_DIR:-$(xcode-select -p)} in
    */CommandLineTools*) export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer ;;
  esac
  xcodebuild -version >/dev/null
fi

WORK=${WORK:-$HOME/kodi-builds/$(basename "$SOURCE")}
mkdir -p "$WORK"
WORK=$(cd "$WORK" && pwd)
APP=$(awk '$1 == "APP_NAME" {print $2}' "$SOURCE/version.txt")
APP_LC=$(echo "$APP" | tr '[:upper:]' '[:lower:]')
BUILD=$WORK/build-android-$ABI
# Kodi's own ID belongs to Team Kodi: Apple may refuse it, and Android won't update or sit beside their app
if [ -z "$ID" ]; then
  ID=$(awk '$1 == "APP_PACKAGE" {print $2}' "$SOURCE/version.txt")
  [ "$ID" != org.xbmc.kodi ] || ID=au.id.jking.kodi
fi
echo "Building $APP ($ID) for Android ($CPU) in $WORK"

[ -d "$SDK/ndk" ] || { echo "No Android NDK in $SDK. Run setup-android.sh first." >&2; exit 1; }
if [ ! -f "$KEYSTORE" ]; then
  echo "WARNING: $KEYSTORE is missing, so this makes a new key. Android won't install the APK" \
       "over an app that was signed with another key." >&2
  mkdir -p "$(dirname "$KEYSTORE")"
  keytool -genkeypair -keystore "$KEYSTORE" -alias androiddebugkey \
    -dname "CN=Android Debug,O=Android,C=US" -keypass android -storepass android \
    -keyalg RSA -keysize 2048 -validity 10000
fi
KEYSTORE=$(cd "$(dirname "$KEYSTORE")" && pwd)/$(basename "$KEYSTORE")

cd "$SOURCE/tools/depends"
if [ -z "$APP_ONLY" ]; then
  # make skips what it has built before, so a new place for the libraries needs a fresh start
  if [ ! -d "$WORK/depends" ] && ls target/*/.installed-* >/dev/null 2>&1; then
    echo "The libraries of this checkout were installed somewhere else, or deleted. Run
      git -C $SOURCE clean -xdf tools/depends
  and start again." >&2
    exit 1
  fi
  [ -x configure ] || ./bootstrap
  # Both ABIs share the prefix, as their build tools are the same
  ./configure --host=$HOST --with-sdk-path="$SDK" --prefix="$WORK/depends" \
    --with-tarballs="${TARBALLS:-$HOME/kodi-builds/tarballs}" --disable-debug
  # OpenJDK's configure stops if Java prints anything extra
  env -u JAVA_TOOL_OPTIONS -u _JAVA_OPTIONS make -j"$JOBS"
elif ! grep -q "^HOST=$HOST$" Makefile.include; then
  echo "The checkout is set up for another ABI. Run this without --app-only." >&2
  exit 1
fi
PREFIX=$(awk -F= '$1 == "PREFIX" {print $2; exit}' Makefile.include)

if [ -n "$BLURAY" ]; then
  # CMake builds libbluray, unless it finds an installed one or a finished build
  rm -rf "$PREFIX"/lib/libbluray.* "$PREFIX/lib/pkgconfig/libbluray.pc" "$PREFIX"/share/java/libbluray* \
    "$BUILD/build/build-libbluray"
fi

make -C target/cmakebuildsys BUILD_DIR="$BUILD" \
  CMAKE_EXTRA_ARGUMENTS="-DAPP_PACKAGE=$ID ${CMAKE_EXTRA_ARGUMENTS:-}"
# Java files of another ID would be compiled too
JAVA=$BUILD/tools/android/packaging/xbmc/java
[ -d "$JAVA/${ID//.//}" ] || rm -rf "$JAVA"
# CMake only defines GUID_ANDROID in the run that builds crossguid, and not once it is installed
GUID=$PREFIX/include/crossguid/guid.hpp
if [ -f "$GUID" ] && ! grep -q '^#define GUID_ANDROID' "$GUID"; then
  printf '#ifndef GUID_ANDROID\n#define GUID_ANDROID\n#endif\n' | cat - "$GUID" > "$GUID.new"
  mv "$GUID.new" "$GUID"
fi

export KODI_ANDROID_STORE_FILE=$KEYSTORE
export GRADLE_USER_HOME=$WORK/gradle
mkdir -p "$GRADLE_USER_HOME/init.d"
rm -f "$GRADLE_USER_HOME/init.d/maven-mirror.gradle"
if [ -n "$MAVEN_MIRROR" ]; then
  cat > "$GRADLE_USER_HOME/init.d/maven-mirror.gradle" <<'GRADLE'
def swap = { repositories ->
  repositories.all { repository ->
    if (repository instanceof MavenArtifactRepository && repository.url.host == 'repo.maven.apache.org')
      repository.url = new URI('https://maven-central.storage-download.googleapis.com/maven2/')
  }
}
allprojects {
  swap(buildscript.repositories)
  swap(repositories)
}
GRADLE
fi

make -C "$BUILD" -j"$JOBS"
make -C "$BUILD" -j"$JOBS" apk
APK=$WORK/$APP-Android-$CPU.apk
mv "$SOURCE/${APP_LC}app-$CPU-release.apk" "$APK"
BUILD_TOOLS=$(ls -d "$SDK"/build-tools/* | sort -V | tail -1)
"$BUILD_TOOLS/apksigner" verify --print-certs "$APK" | head -3
echo "Done: $APK"
