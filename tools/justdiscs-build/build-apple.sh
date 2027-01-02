#!/bin/bash
# Builds JustDiscs or plain Kodi for Apple TV, iPhone/iPad or their simulators, on an Apple
# silicon Mac with Xcode. It builds whatever the source folder holds. See README.md.
set -euo pipefail

usage() {
  cat <<USAGE
Usage: $(basename "$0") tvos|ios|tvos-simulator|ios-simulator [options]
  --source DIR   checkout to build [the one this script is in]
  --work DIR     where libraries, build and package go [~/kodi-builds/<name of source>]
  --id ID        the app's ID, without -tvos or -ios [the source's, or au.id.jking.kodi for plain Kodi]
  --team ID      let Xcode sign the app for this team, instead of making an unsigned package
  --project      stop once the Xcode project is there, to go on in Xcode
  --app-only     don't look at the libraries again
  --bluray       build libbluray again, after a change to it or its patches
  --force        build even if the app won't start with this Xcode
  --jobs N       [number of CPUs]
USAGE
}

case ${1:-} in
  tvos) SDK=appletvos NAME=AppleTV ;;
  ios) SDK=iphoneos NAME=iOS ;;
  tvos-simulator) SDK=appletvsimulator ;;
  ios-simulator) SDK=iphonesimulator ;;
  -h|--help) usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac
TARGET=$1; shift
HERE=$(cd "$(dirname "$0")" && pwd)
SOURCE=$(cd "$HERE/../.." && pwd)
WORK='' ID='' TEAM='' PROJECT_ONLY='' APP_ONLY='' BLURAY='' FORCE=''
JOBS=$(getconf _NPROCESSORS_ONLN)
while [ $# -gt 0 ]; do
  case $1 in
    --source) SOURCE=$(cd "$2" && pwd); shift 2 ;;
    --work) WORK=$2; shift 2 ;;
    --id) ID=$2; shift 2 ;;
    --team) TEAM=$2; shift 2 ;;
    --project) PROJECT_ONLY=yes; shift ;;
    --app-only) APP_ONLY=yes; shift ;;
    --bluray) BLURAY=yes; shift ;;
    --force) FORCE=yes; shift ;;
    --jobs) JOBS=$2; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done
fail() { echo "Error: $*" >&2; exit 1; }

# Homebrew's libraries and the Command Line Tools would otherwise end up in the build
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
case ${DEVELOPER_DIR:-$(xcode-select -p)} in
  */CommandLineTools*) export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer ;;
esac
XCODE=$(xcodebuild -version | awk 'NR == 1 {print int($2)}')
[ -n "$XCODE" ] || fail "no Xcode found"

WORK=${WORK:-$HOME/kodi-builds/$(basename "$SOURCE")}
mkdir -p "$WORK"
WORK=$(cd "$WORK" && pwd)
APP=$(awk '$1 == "APP_NAME" {print $2}' "$SOURCE/version.txt")
APP_LC=$(echo "$APP" | tr '[:upper:]' '[:lower:]')
BUILD=$WORK/build-$TARGET
# Kodi's own ID belongs to Team Kodi: Apple may refuse it, and Android won't update or sit beside their app
if [ -z "$ID" ]; then
  ID=$(awk '$1 == "APP_PACKAGE" {print $2}' "$SOURCE/version.txt")
  [ "$ID" != org.xbmc.kodi ] || ID=au.id.jking.kodi
fi
ID=$ID-${TARGET%-simulator}
echo "Building $APP ($ID) for $TARGET with Xcode $XCODE in $WORK"

PLIST=$SOURCE/xbmc/platform/darwin/${TARGET%-simulator}/Info.plist.in
if [ "$XCODE" -ge 27 ] && [ -z "$FORCE" ] && ! grep -q UIApplicationSceneManifest "$PLIST"; then
  fail "this source has no UIScene support. Built with Xcode 27 or newer it would stop at the
  start. Use Xcode 26 (DEVELOPER_DIR=/Applications/Xcode-26.app/Contents/Developer). See README.md."
fi

# Kodi deletes the Top Shelf extension's profile after Xcode put it in, so the app can't be installed
if [ -n "$TEAM" ] && [ "$TARGET" = tvos ] &&
   ! grep -q ENABLE_TOPSHELF "$SOURCE/cmake/scripts/darwin_embedded/ExtraTargets.cmake"; then
  PATCH=$HERE/kodi-topshelf-profile.patch
  if ! git -C "$SOURCE" apply --reverse --check "$PATCH" 2>/dev/null; then
    git -C "$SOURCE" apply "$PATCH" || fail "$PATCH doesn't fit this Kodi any more. See README.md."
    echo "Applied $(basename "$PATCH") to $SOURCE"
  fi
fi

cd "$SOURCE/tools/depends"
if [ -z "$APP_ONLY" ]; then
  # make skips what it has built before, so a new place for the libraries needs a fresh start
  if [ ! -d "$WORK/depends" ] && ls target/*/.installed-* >/dev/null 2>&1; then
    fail "the libraries of this checkout were installed somewhere else, or deleted. Run
      git -C $SOURCE clean -xdf tools/depends
  and start again."
  fi
  [ -x configure ] || ./bootstrap
  ./configure --host=aarch64-apple-darwin --with-platform="$TARGET" --prefix="$WORK/depends" \
    --with-tarballs="${TARBALLS:-$HOME/kodi-builds/tarballs}" --disable-debug
  make -j"$JOBS"
elif ! grep -q "^TARGET_PLATFORM=$SDK" Makefile.include; then
  fail "the checkout is set up for another platform. Run this without --app-only."
fi

PREFIX=$(awk -F= '$1 == "PREFIX" {print $2; exit}' Makefile.include)
if [ -n "$BLURAY" ]; then
  # CMake builds libbluray, unless it finds an installed one or a finished build
  rm -rf "$PREFIX"/lib/libbluray.* "$PREFIX/lib/pkgconfig/libbluray.pc" "$PREFIX"/share/java/libbluray* \
    "$BUILD/build/build-libbluray"
fi

make -C target/cmakebuildsys BUILD_DIR="$BUILD" \
  CMAKE_EXTRA_ARGUMENTS="-DPLATFORM_BUNDLE_IDENTIFIER=$ID ${TEAM:+-DDEVELOPMENT_TEAM=$TEAM} ${CMAKE_EXTRA_ARGUMENTS:-}"
[ -z "$PROJECT_ONLY" ] || { echo "Done: $BUILD/kodi.xcodeproj, scheme $APP_LC"; exit 0; }

if [ -n "$TEAM" ]; then SIGNING=-allowProvisioningUpdates; else SIGNING=CODE_SIGNING_ALLOWED=NO; fi
xcodebuild -project "$BUILD/kodi.xcodeproj" -target "$APP_LC" -configuration Release \
  -sdk "$SDK" -jobs "$JOBS" "$SIGNING" build
BUNDLE=$BUILD/build/Release-$SDK/$APP.app
# Not grep -q: it would stop nm early, which counts as a failure here
if [ -d "$PREFIX/share/openjdk" ] &&
   ! nm "$BUNDLE/$APP" 2>/dev/null | grep ' T _JNI_CreateJavaVM' >/dev/null; then
  fail "Java isn't in the app, so Java disc menus won't work. See README.md."
fi

if [ -n "$TEAM" ] || [ "$TARGET" != "${TARGET%-simulator}" ]; then
  echo "Done: $BUNDLE"
  exit 0
fi
PACKAGE=$WORK/$APP-$NAME-unsigned
rm -rf "$PACKAGE" "$PACKAGE.zip"
mkdir "$PACKAGE"
cp -Rc "$BUNDLE" "$PACKAGE/"
cp "$HERE/sign-apple.sh" "$PACKAGE/sign.sh"
ditto -c -k --keepParent --norsrc --noextattr "$PACKAGE" "$PACKAGE.zip"
echo "Done: $PACKAGE.zip. Sign it with the sign.sh inside. See README.md."
