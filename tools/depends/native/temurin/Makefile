include ../../Makefile.include
PREFIX=$(NATIVEPREFIX)
PLATFORM=$(NATIVEPLATFORM)
DEPS = ../../Makefile.include Makefile ../../download-files.include

# A ready-built JDK: it builds target/openjdk and libbluray's jars
APPNAME=temurin
VERSION=27.0.1.1_4
ifeq ($(NATIVE_OS),linux)
  ARCHIVE=OpenJDK27U-jdk_x64_linux_hotspot_$(VERSION).tar.gz
  SHA512=983032e741f48989a600c1f4ae325fb6ca25c4c611d0476d088795772b71d1bec73c55ff88839a9a731bae9439fe186bc72a4a9e32ea7f86c677110366aaaf39
else
  ARCHIVE=OpenJDK27U-jdk_aarch64_mac_hotspot_$(VERSION).tar.gz
  SHA512=0f96b509c5c7ecac0c180e2ddd7fccf97031c9cad4a5b8cb262c5b10133fe66faa57f8588030684da5eabd40cc2117f51cff2817bb5bccdd702ec146f4dad784
  HOME_DIR=Contents/Home
endif
FULL_URL=https://github.com/adoptium/temurin27-binaries/releases/download/jdk-27.0.1.1%2B4/$(ARCHIVE)
include ../../download-files.include

all: .installed-$(PLATFORM)

.installed-$(PLATFORM): $(DEPS) | $(TARBALLS_LOCATION)/$(ARCHIVE).$(HASH_TYPE)
	rm -rf $(PLATFORM) $(PREFIX)/share/temurin; mkdir -p $(PLATFORM) $(PREFIX)/share
	cd $(PLATFORM); $(ARCHIVE_TOOL) $(ARCHIVE_TOOL_FLAGS) $(TARBALLS_LOCATION)/$(ARCHIVE)
	mv $(PLATFORM)/$(HOME_DIR) $(PREFIX)/share/temurin
# For Android libbluray wants the headers of Linux, which are the same
	test -d $(PREFIX)/share/temurin/include/linux || ln -s darwin $(PREFIX)/share/temurin/include/linux
	touch $@

clean:
	rm -f .installed-$(PLATFORM)

distclean::
	rm -rf $(PLATFORM) .installed-$(PLATFORM)
