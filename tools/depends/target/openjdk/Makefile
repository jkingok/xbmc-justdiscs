include ../../Makefile.include OPENJDK-VERSION ../../download-files.include
DEPS = ../../Makefile.include OPENJDK-VERSION Makefile package.sh ../../download-files.include \
                                  001-ios-port.patch \
                                  002-ios-in-process.patch \
                                  003-ios-desktop.patch \
                                  004-zero-apple-arguments.patch \
                                  005-tvos.patch

# The Java VM for BD-J menus: Zero, as iOS and tvOS allow no generated code, in one static library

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

# OpenJDK's configure and make reject or misread these
CLEAN_ENV=env -u MAKEFLAGS -u MFLAGS -u MAKELEVEL -u MAKEOVERRIDES -u CC -u CXX -u CPP -u LD -u AR \
              -u CFLAGS -u CXXFLAGS -u CPPFLAGS -u LDFLAGS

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

LIBDYLIB=$(PLATFORM)/build/runtime/libjava-all.a

all: .installed-$(PLATFORM)

.configured-$(PLATFORM): $(DEPS) | $(TARBALLS_LOCATION)/$(ARCHIVE).$(HASH_TYPE)
	rm -rf $(PLATFORM); mkdir -p $(PLATFORM)
	cd $(PLATFORM); $(ARCHIVE_TOOL) $(ARCHIVE_TOOL_FLAGS) $(TARBALLS_LOCATION)/$(ARCHIVE)
	cd $(PLATFORM); patch -p1 -i ../001-ios-port.patch
	cd $(PLATFORM); patch -p1 -i ../002-ios-in-process.patch
	cd $(PLATFORM); patch -p1 -i ../003-ios-desktop.patch
	cd $(PLATFORM); patch -p1 -i ../004-zero-apple-arguments.patch
	cd $(PLATFORM); patch -p1 -i ../005-tvos.patch
# java.desktop wants the headers of CUPS, which only the macOS SDK has
	mkdir -p $(PLATFORM)/build/cups
	ln -s "$$(xcrun --sdk macosx --show-sdk-path)/usr/include/cups" $(PLATFORM)/build/cups/cups
	cd $(PLATFORM); $(CLEAN_ENV) $(CONFIGURE)
	touch $@

$(LIBDYLIB): .configured-$(PLATFORM)
	cd $(PLATFORM); $(CLEAN_ENV) $(MAKE) CONF=kodi static-libs-image $(JDK_MODULES:%=%-java) java.base-copy java.base-gendata
	./package.sh $(PLATFORM)/build $(BOOT_JDK) $(PREFIX)/lib/libffi.a \
	  $(TARGET_PLATFORM) $(APPLE_OS)$(SIMULATOR) $(APPLE_DEPLOYMENT_TARGET) "$(JDK_MODULES)" "$(JDK_LIBS)"

.installed-$(PLATFORM): $(LIBDYLIB)
	rm -rf $(PREFIX)/share/openjdk; mkdir -p $(PREFIX)/share
	cp -R $(PLATFORM)/build/runtime $(PREFIX)/share/openjdk
	touch $@

clean:
	rm -rf $(PLATFORM)/build/kodi $(PLATFORM)/build/runtime .installed-$(PLATFORM) .configured-$(PLATFORM)

distclean::
	rm -rf $(PLATFORM) .installed-$(PLATFORM) .configured-$(PLATFORM)
