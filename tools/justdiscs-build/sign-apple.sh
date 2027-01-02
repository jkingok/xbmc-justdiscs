#!/bin/bash
# Signs the unsigned app beside this script for an Apple TV, iPhone or iPad.
#   ./sign.sh "<identity>" <file.mobileprovision> [<Top Shelf's file.mobileprovision>]
#   <identity>: a name or number from: security find-identity -v -p codesigning
#   the second profile is only for plain Kodi on Apple TV. Without it, the Top Shelf is left out
#   ./sign.sh - -      signs without a certificate, only to test the script; it can't be installed
set -euo pipefail
cd "$(dirname "$0")"
[ $# = 2 ] || [ $# = 3 ] || { sed -n '2,6s/^# *//p' "$0"; exit 1; }
ID=$1; PROFILE=$2; EXT_PROFILE=${3:-}
fail() { echo "Error: $*" >&2; exit 1; }
get() { /usr/libexec/PlistBuddy -c "Print :$2" "$1" 2>/dev/null; }
set -- *.app
[ $# = 1 ] && [ -d "$1" ] || fail "there must be one .app in $PWD"
APP=$1
chmod -R u+w "$APP"  # some of Java's files are read-only
BUNDLE=$(get "$APP/Info.plist" CFBundleIdentifier)
EXECUTABLE=$(get "$APP/Info.plist" CFBundleExecutable)
case $(get "$APP/Info.plist" CFBundleSupportedPlatforms:0) in
  AppleTVOS) PLATFORM=tvOS ;;
  iPhoneOS) PLATFORM=iOS ;;
  *) fail "this app isn't for a device" ;;
esac
EXT=$(find "$APP/PlugIns" -maxdepth 1 -name '*.appex' 2>/dev/null || true)
[ "$(printf '%s' "$EXT" | grep -c ^)" -le 1 ] || fail "this app has more than one extension"
if [ -z "$EXT" ] && [ -n "$EXT_PROFILE" ]; then
  fail "this app has no extension, so it takes one profile"
elif [ -n "$EXT" ] && [ "$PROFILE" != - ] && [ -z "$EXT_PROFILE" ]; then
  echo "One profile, so this leaves out $(basename "$EXT"). To have it later, start from the zip again."
  rm -rf "$EXT"
  rmdir "$APP/PlugIns" 2>/dev/null || true
  EXT=''
fi
# Kodi shares the Top Shelf's pictures with it through this group
GROUP=${EXT:+group.$BUNDLE}
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT

# Puts a profile into a bundle, and writes the entitlements that it grants to a file
provision() {
  local bundle=$1 profile=$2 ent=$3 id end team full prefix allowed
  plutil -create xml1 "$ent"
  if [ "$profile" = - ]; then rm -f "$bundle/embedded.mobileprovision"; return; fi
  [ -f "$profile" ] || fail "no such file: $profile"
  id=$(get "$bundle/Info.plist" CFBundleIdentifier)
  security cms -D -i "$profile" -o "$T/profile.plist" 2>/dev/null || fail "can't read $profile"
  get "$T/profile.plist" Platform | grep -qw $PLATFORM || fail "$profile isn't for $PLATFORM"
  end=$(plutil -extract ExpirationDate raw "$T/profile.plist")
  [ "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \< "$end" ] || fail "$profile expired on $end"
  team=$(get "$T/profile.plist" TeamIdentifier:0)
  full=$(get "$T/profile.plist" Entitlements:application-identifier)
  prefix=${full%%.*}; allowed=${full#*.}
  # shellcheck disable=SC2254  # a wildcard profile is meant to match as a pattern
  case $id in $allowed) ;; *) fail "the profile is for $allowed, and this is $id" ;; esac
  # What the profile grants, with the bundle's own ID in place of a wildcard
  P() { /usr/libexec/PlistBuddy -c "$1" "$ent"; }
  P "Add :application-identifier string $prefix.$id"
  P "Add :com.apple.developer.team-identifier string $team"
  P "Add :keychain-access-groups array"
  P "Add :keychain-access-groups:0 string $prefix.$id"
  if [ -n "$GROUP" ]; then
    get "$T/profile.plist" Entitlements:com.apple.security.application-groups > "$T/groups" || true
    grep -qxF "    $GROUP" "$T/groups" || fail "the profile for $id lacks the App Group $GROUP"
    P "Add :com.apple.security.application-groups array"
    P "Add :com.apple.security.application-groups:0 string $GROUP"
  fi
  if [ "$(get "$T/profile.plist" Entitlements:get-task-allow)" = true ]; then
    P "Add :get-task-allow bool true"
  fi
  cp "$profile" "$bundle/embedded.mobileprovision"
  echo "$id: profile for team $team, valid until $end"
}
provision "$APP" "$PROFILE" "$T/ent.plist"
[ -z "$EXT" ] || provision "$EXT" "${EXT_PROFILE:--}" "$T/ext.plist"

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
[ -z "$EXT" ] || sign --entitlements "$T/ext.plist" "$EXT"
sign --entitlements "$T/ent.plist" "$APP"

codesign --verify --deep --strict --verbose=2 "$APP"
echo "Signed $BUNDLE: $(wc -l < "$T/code" | tr -d ' ') nested files, then the app."
