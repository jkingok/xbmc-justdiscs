#!/bin/bash
# Signs the unsigned app beside this script for an Apple TV, iPhone or iPad.
#   ./sign.sh "<identity>" <file.mobileprovision>
#   <identity>: a name or number from: security find-identity -v -p codesigning
#   ./sign.sh - -      signs without a certificate, only to test the script; it can't be installed
set -euo pipefail
cd "$(dirname "$0")"
[ $# = 2 ] || { sed -n '2,5s/^# *//p' "$0"; exit 1; }
ID=$1; PROFILE=$2
fail() { echo "Error: $*" >&2; exit 1; }
get() { /usr/libexec/PlistBuddy -c "Print :$2" "$1" 2>/dev/null; }
set -- *.app
[ $# = 1 ] && [ -d "$1" ] || fail "there must be one .app in $PWD"
APP=$1
chmod -R u+w "$APP"  # some of Java's files are read-only
[ "$PROFILE" = - ] || [ -f "$PROFILE" ] || fail "no such file: $PROFILE"
BUNDLE=$(get "$APP/Info.plist" CFBundleIdentifier)
EXECUTABLE=$(get "$APP/Info.plist" CFBundleExecutable)
case $(get "$APP/Info.plist" CFBundleSupportedPlatforms:0) in
  AppleTVOS) PLATFORM=tvOS ;;
  iPhoneOS) PLATFORM=iOS ;;
  *) fail "this app isn't for a device" ;;
esac
[ -z "$(find "$APP" -name '*.appex')" ] ||
  fail "an app with an extension (plain Kodi's Top Shelf) needs a second profile: sign it in Xcode"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
plutil -create xml1 "$T/ent.plist"

if [ "$PROFILE" != - ]; then
  security cms -D -i "$PROFILE" -o "$T/profile.plist" 2>/dev/null || fail "can't read $PROFILE"
  get "$T/profile.plist" Platform | grep -qw $PLATFORM || fail "this profile isn't for $PLATFORM"
  END=$(plutil -extract ExpirationDate raw "$T/profile.plist")
  [ "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \< "$END" ] || fail "this profile expired on $END"
  TEAM=$(get "$T/profile.plist" TeamIdentifier:0)
  FULL=$(get "$T/profile.plist" Entitlements:application-identifier)
  PREFIX=${FULL%%.*}; ALLOWED=${FULL#*.}
  # shellcheck disable=SC2254  # a wildcard profile is meant to match as a pattern
  case $BUNDLE in $ALLOWED) ;; *) fail "the profile is for $ALLOWED, the app is $BUNDLE" ;; esac
  # What the profile grants, with the app's own ID in place of a wildcard
  P() { /usr/libexec/PlistBuddy -c "$1" "$T/ent.plist"; }
  P "Add :application-identifier string $PREFIX.$BUNDLE"
  P "Add :com.apple.developer.team-identifier string $TEAM"
  P "Add :keychain-access-groups array"
  P "Add :keychain-access-groups:0 string $PREFIX.$BUNDLE"
  if [ "$(get "$T/profile.plist" Entitlements:get-task-allow)" = true ]; then
    P "Add :get-task-allow bool true"
  fi
  cp "$PROFILE" "$APP/embedded.mobileprovision"
  echo "Profile for team $TEAM, valid until $END"
else
  rm -f "$APP/embedded.mobileprovision"
fi

xattr -cr "$APP"
sign() { codesign --force --sign "$ID" --timestamp=none --generate-entitlement-der "$@"; }
# Nested code first, the deepest first: loose Mach-O files, then bundles, then the app
find "$APP" -type f ! -path "$APP/$EXECUTABLE" -print0 | while IFS= read -r -d '' f; do
  case $(file -b "$f") in Mach-O*) printf '%s\n' "$f" ;; esac
done > "$T/code"
find "$APP" -depth -mindepth 1 -type d \( -name '*.framework' -o -name '*.bundle' \) -print > "$T/bundles"
while IFS= read -r f; do sign "$f"; done < "$T/code"
while IFS= read -r b; do
  [ -f "$b/Info.plist" ] || continue
  X=$(get "$b/Info.plist" CFBundleExecutable || true)
  if [ -n "$X" ] && [ -f "$b/$X" ]; then sign "$b"; fi
done < "$T/bundles"
sign --entitlements "$T/ent.plist" "$APP"

codesign --verify --deep --strict --verbose=2 "$APP"
echo "Signed $BUNDLE: $(wc -l < "$T/code" | tr -d ' ') nested files, then the app."
