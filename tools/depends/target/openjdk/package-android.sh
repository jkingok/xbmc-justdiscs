#!/bin/bash
# Makes <build dir>/runtime from OpenJDK's build: java.home as home, and its libraries as lib
set -euo pipefail

BUILD=$(cd "$1" && pwd)
BOOT_JDK=$2 MODULES=$3 STRIP=$4
JDK=$BUILD/kodi/jdk
OUT=$BUILD/runtime
TMP=$(mktemp -d "$BUILD/package.XXXXXX")
mkdir -p "$OUT/home" "$OUT/lib" "$TMP/modules" "$TMP/jmods"

# The classes as one image: Java starts faster than from single files
for module in $MODULES; do
  mkdir "$TMP/modules/$module"
  tar -C "$JDK/modules/$module" -ch --exclude='_the.*' . | tar -C "$TMP/modules/$module" -x
done
# jlink only accepts the java.base of its own build: ours is of the same release, named otherwise
RELEASE=java.base/jdk/internal/misc/resources/release.txt
"$BOOT_JDK/bin/jimage" extract --dir "$TMP/host" --include "regex:/$RELEASE" "$BOOT_JDK/lib/modules"
cp "$TMP/host/$RELEASE" "$TMP/modules/$RELEASE"
for module in $MODULES; do
  "$BOOT_JDK/bin/jmod" create --class-path "$TMP/modules/$module" --target-platform linux-aarch64 \
    "$TMP/jmods/$module.jmod"
done
"$BOOT_JDK/bin/jlink" --module-path "$TMP/jmods" --add-modules "$(echo $MODULES | tr ' ' ,)" \
  --strip-java-debug-attributes --output "$TMP/image"

tar -C "$JDK" -ch --exclude='*.so' conf lib | tar -C "$OUT/home" -x
cp "$TMP/image/lib/modules" "$OUT/home/lib/modules"
for library in "$JDK"/lib/*.so "$JDK/lib/client/libjvm.so"; do
  "$STRIP" --strip-unneeded -o "$OUT/lib/$(basename "$library")" "$library"
done
