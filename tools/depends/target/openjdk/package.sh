#!/bin/bash
# Makes <build dir>/runtime from OpenJDK's build: libjava-all.a, and java.home as lib
set -euo pipefail

BUILD=$(cd "$1" && pwd)
BOOT_JDK=$2 LIBFFI=$3 SDK=$4 PLATFORM=$5 MIN=$6 MODULES=$7 LIBS=$8
IMAGES=$BUILD/kodi/images/static-libs/lib
JDK=$BUILD/kodi/jdk
OUT=${BUILD:?}/runtime
TMP=${BUILD:?}/runtime-tmp
rm -rf "$OUT" "$TMP"
mkdir -p "$OUT/lib" "$TMP/modules" "$TMP/jmods"

# One object that exports only what is looked up by name, so that its FreeType,
# HarfBuzz, JPEG, LCMS and libffi can't meet the app's
printf '%s\n' '_JNI_*' '_JVM_*' '_Java_*' '_JIMAGE_*' '_ZIP_*' '_JDK_*' '_j2d_mlib_*' '_jio_*' \
  '_AWT*' '_JNU_*' '_GetStringPlatformChars' '_VerifyClass*' > "$TMP/exports.txt"
OBJECTS=(-force_load "$IMAGES/zero/libjvm.a")
for lib in $LIBS; do OBJECTS+=(-force_load "$IMAGES/lib$lib.a"); done
xcrun --sdk "$SDK" ld -r -arch arm64 \
  -platform_version "$PLATFORM" "$MIN" "$(xcrun --sdk "$SDK" --show-sdk-version)" \
  -syslibroot "$(xcrun --sdk "$SDK" --show-sdk-path)" \
  "${OBJECTS[@]}" "$LIBFFI" -exported_symbols_list "$TMP/exports.txt" -o "$TMP/java-all.o"
xcrun --sdk "$SDK" libtool -static -o "$OUT/libjava-all.a" "$TMP/java-all.o"

# The classes as one image: Java starts 1.5 s faster than from single files
for module in $MODULES; do cp -RL "$JDK/modules/$module" "$TMP/modules/"; done
find "$TMP/modules" -name '_the.*' -delete
# jlink only accepts the java.base of its own build: ours is of the same release, named otherwise
RELEASE=java.base/jdk/internal/misc/resources/release.txt
"$BOOT_JDK/bin/jimage" extract --dir "$TMP/host" --include "regex:/$RELEASE" "$BOOT_JDK/lib/modules"
cp "$TMP/host/$RELEASE" "$TMP/modules/$RELEASE"
for module in $MODULES; do
  "$BOOT_JDK/bin/jmod" create --class-path "$TMP/modules/$module" --target-platform macos-aarch64 \
    "$TMP/jmods/$module.jmod"
done
"$BOOT_JDK/bin/jlink" --module-path "$TMP/jmods" --add-modules "$(echo $MODULES | tr ' ' ,)" \
  --strip-java-debug-attributes --output "$TMP/image"

cp -RL "$JDK/conf" "$JDK/lib" "$OUT/lib/"
cp "$TMP/image/lib/modules" "$OUT/lib/lib/modules"
rm -rf "$TMP"
