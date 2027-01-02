include ../../Makefile.include OPENJDK-VERSION ../../download-files.include
DEPS = ../../Makefile.include OPENJDK-VERSION Makefile package.sh ../../download-files.include \
                                  001-ios-port.patch \
                                  002-ios-in-process.patch \
                                  003-ios-desktop.patch \
                                  004-zero-apple-arguments.patch \
                                  005-tvos.patch \
                                  006-android.patch package-android.sh

# The Java VM for BD-J menus: Zero, as iOS and tvOS allow no generated code, in one static library.
# Android allows it, so there it is HotSpot's client VM, in shared libraries.

ifeq ($(findstring appletv,$(TARGET_PLATFORM)),appletv)
  APPLE_OS=tvos
else
  APPLE_OS=ios
endif
ifeq ($(findstring simulator,$(TARGET_PLATFORM)),simulator)
  SIMULATOR=-simulator
endif
CLANG_TARGET=arm64-apple-$(APPLE_OS)$(APPLE_DEPLOYMENT_TARGET)$(SIMULATOR)

BOOT_JDK=$(NATIVEPREFIX)/share/temurin
JDK_MODULES=java.base java.datatransfer java.desktop java.logging java.management java.naming \
            java.net.http java.prefs java.rmi java.security.sasl java.xml \
            jdk.charsets jdk.localedata jdk.unsupported
JDK_LIBS=java nio net zip jimage verify extnet fallbackLinker syslookup management prefs rmi \
         awt mlib_image lcms javajpeg freetype fontmanager

JDK_LIB_MODULES=java.base java.desktop java.management java.prefs java.rmi

# OpenJDK's configure and make reject or misread these
CLEAN_ENV=env -u MAKEFLAGS -u MFLAGS -u MAKELEVEL -u MAKEOVERRIDES -u CC -u CXX -u CPP -u LD -u AR \
              -u CFLAGS -u CXXFLAGS -u CPPFLAGS -u LDFLAGS

ifeq ($(OS),android)
ifeq ($(CPU),arm64-v8a)
  CLANG_TARGET=aarch64-linux-android$(NDK_LEVEL)
else ifeq ($(CPU),x86_64)
  CLANG_TARGET=x86_64-linux-android$(NDK_LEVEL)
else
  CLANG_TARGET=armv7a-linux-androideabi$(NDK_LEVEL)
  CLANG_FLAGS=-mfloat-abi=softfp -marm
  ABI_PROFILE=--with-abi-profile=arm-vfp-sflt
endif
PATCHES=006-android.patch
CUPS_HEADERS=$(if $(filter osx,$(NATIVE_OS)),$$(xcrun --sdk macosx --show-sdk-path))/usr/include/cups
LIBDYLIB=$(PLATFORM)/build/runtime/lib/libjvm.so

CONFIGURE=bash configure \
  BUILD_CC=$(CC_BINARY_FOR_BUILD) \
  BUILD_CXX=$(CXX_BINARY_FOR_BUILD) \
  --disable-warnings-as-errors \
  --disable-precompiled-headers \
  --openjdk-target=$(HOST) \
  --with-conf-name=kodi \
  --with-jvm-variants=client \
  --with-native-debug-symbols=none \
  --enable-headless-only \
  --with-freetype=bundled \
  --with-toolchain-type=clang \
  --with-toolchain-path=$(TOOLCHAIN)/bin \
  --with-sysroot=$(TOOLCHAIN)/sysroot \
  --with-boot-jdk=$(BOOT_JDK) \
  --with-libffi-include=$(PREFIX)/include \
  --with-libffi-lib=$(PREFIX)/lib \
  --with-fontconfig-include=$(PREFIX)/include \
  --with-cups-include=$(abspath $(PLATFORM))/build/cups \
  --with-extra-cflags="-target $(CLANG_TARGET) $(CLANG_FLAGS)" \
  --with-extra-cxxflags="-target $(CLANG_TARGET) $(CLANG_FLAGS)" \
  --with-extra-ldflags="-target $(CLANG_TARGET) -Wl,-z,max-page-size=16384 -Wl,--undefined-version -L$(abspath $(PLATFORM))/build/stubs" \
  $(ABI_PROFILE)
else
PATCHES=001-ios-port.patch 002-ios-in-process.patch 003-ios-desktop.patch \
        004-zero-apple-arguments.patch 005-tvos.patch
CUPS_HEADERS=$$(xcrun --sdk macosx --show-sdk-path)/usr/include/cups
LIBDYLIB=$(PLATFORM)/build/runtime/libjava-all.a

CONFIGURE=bash configure \
  --disable-warnings-as-errors \
  --openjdk-target=aarch64-macos-ios \
  --with-conf-name=kodi \
  --with-boot-jdk=$(BOOT_JDK) \
  --with-libffi-include=$(PREFIX)/include \
  --with-libffi-lib=$(PREFIX)/lib \
  --with-cups-include=$(abspath $(PLATFORM))/build/cups \
  --with-sysroot=$(SDKROOT) \
  --with-extra-cflags="-target $(CLANG_TARGET)" \
  --with-extra-cxxflags="-target $(CLANG_TARGET)" \
  --with-extra-ldflags="-target $(CLANG_TARGET)"
endif

all: .installed-$(PLATFORM)

.configured-$(PLATFORM): $(DEPS) | $(TARBALLS_LOCATION)/$(ARCHIVE).$(HASH_TYPE)
	rm -rf $(PLATFORM); mkdir -p $(PLATFORM)
	cd $(PLATFORM); $(ARCHIVE_TOOL) $(ARCHIVE_TOOL_FLAGS) $(TARBALLS_LOCATION)/$(ARCHIVE)
	cd $(PLATFORM); for patch in $(PATCHES); do patch -p1 -i ../$$patch || exit 1; done
# java.desktop wants the headers of CUPS, which no target has
	mkdir -p $(PLATFORM)/build/cups
	ln -s "$(CUPS_HEADERS)" $(PLATFORM)/build/cups/cups
ifeq ($(OS),android)
# Android has these in its libc
	mkdir -p $(PLATFORM)/build/stubs
	$(AR) rcs $(PLATFORM)/build/stubs/librt.a
	$(AR) rcs $(PLATFORM)/build/stubs/libpthread.a
endif
	cd $(PLATFORM); $(CLEAN_ENV) $(CONFIGURE)
	touch $@

$(LIBDYLIB): .configured-$(PLATFORM)
ifeq ($(OS),android)
	cd $(PLATFORM); $(CLEAN_ENV) $(MAKE) CONF=kodi hotspot $(JDK_LIB_MODULES:%=%-libs) \
	  $(JDK_MODULES:%=%-java) java.base-copy java.base-gendata java.desktop-copy java.logging-copy
	./package-android.sh $(PLATFORM)/build $(BOOT_JDK) "$(JDK_MODULES)" $(STRIP)
else
	cd $(PLATFORM); $(CLEAN_ENV) $(MAKE) CONF=kodi static-libs-image $(JDK_MODULES:%=%-java) java.base-copy java.base-gendata
	./package.sh $(PLATFORM)/build $(BOOT_JDK) $(PREFIX)/lib/libffi.a \
	  $(TARGET_PLATFORM) $(APPLE_OS)$(SIMULATOR) $(APPLE_DEPLOYMENT_TARGET) "$(JDK_MODULES)" "$(JDK_LIBS)"
endif

.installed-$(PLATFORM): $(LIBDYLIB)
	rm -rf $(PREFIX)/share/openjdk; mkdir -p $(PREFIX)/share
	cp -R $(PLATFORM)/build/runtime $(PREFIX)/share/openjdk
	touch $@

clean:
	rm -rf $(PLATFORM)/build/kodi $(PLATFORM)/build/runtime .installed-$(PLATFORM) .configured-$(PLATFORM)

distclean::
	rm -rf $(PLATFORM) .installed-$(PLATFORM) .configured-$(PLATFORM)
