list(APPEND ARCH_DEFINES -DTARGET_DARWIN_TVOS)
set(ENABLE_AIRTUNES OFF CACHE BOOL "" FORCE)
set(${CORE_SYSTEM_NAME}_SEARCH_CONFIG NO_DEFAULT_PATH CACHE STRING "")
set(PLATFORM_OPTIONAL_DEPS_EXCLUDE CEC)


# Top Shelf extension (recently added items on the tvOS home screen). Needs an
# App Group, so it also adds the application-groups entitlement to the app.
option(ENABLE_TOPSHELF "Build the tvOS Top Shelf extension?" OFF)
if(ENABLE_TOPSHELF)
  list(APPEND ARCH_DEFINES -DHAS_TVOS_TOPSHELF)
endif()

# JustDiscs: a DVD and Blu-ray ISO-over-HTTP player. These only pre-seed the
# cache, so any of them can still be changed with -DENABLE_<NAME>= for bisecting.
option(JUSTDISCS_MINIMAL "Default to the minimal JustDiscs feature set?" ON)
if(JUSTDISCS_MINIMAL)
  # Masters are decrypted ISOs; no CSS.
  set(ENABLE_DVDCSS OFF CACHE BOOL "Enable libdvdcss support?")
  # Blu-ray with HDMV menus. BD-J menus need a Java VM, which tvOS doesn't have.
  set(ENABLE_BLURAY ON CACHE STRING "Enable Bluray?")
  # Needed by libbluray, and to tell a Blu-ray image from a DVD one.
  set(ENABLE_UDFREAD ON CACHE STRING "Enable Udfread?")
  # Discs come from HTTP: no optical drives or other network filesystems.
  set(ENABLE_OPTICAL OFF CACHE BOOL "Enable optical support?")
  set(ENABLE_NFS OFF CACHE STRING "Enable NFS?")
  set(ENABLE_SMBCLIENT OFF CACHE STRING "Enable SmbClient?")
  set(ENABLE_UPNP OFF CACHE BOOL "Enable UPnP support?")
  # No shared MySQL/MariaDB library database.
  set(ENABLE_MARIADBCLIENT OFF CACHE STRING "Enable MariaDBClient?")
  set(ENABLE_MYSQLCLIENT OFF CACHE STRING "Enable MySqlClient?")
  # Colour management LUTs and the unit-test target.
  set(ENABLE_LCMS2 OFF CACHE STRING "Enable LCMS2?")
  set(ENABLE_TESTING OFF CACHE BOOL "Enable testing support?")
  # No Python add-ons. tools/depends skips python3 and its dependencies
  # unless built with JUSTDISCS_PYTHON=yes.
  set(ENABLE_PYTHON OFF CACHE BOOL "Enable python support?")
  # Photo EXIF/IPTC metadata.
  option(JUSTDISCS_NO_EXIV2 "Build without Exiv2?" ON)
  if(JUSTDISCS_NO_EXIV2)
    list(APPEND PLATFORM_REQUIRED_DEPS_EXCLUDE Exiv2)
  endif()
  # Music tags (also ID3 tags in audio streams).
  option(JUSTDISCS_NO_TAGLIB "Build without TagLib?" ON)
  if(JUSTDISCS_NO_TAGLIB)
    list(APPEND PLATFORM_REQUIRED_DEPS_EXCLUDE TagLib)
  endif()
  # curl without HTTP/2 and Brotli. Needs -DENABLE_INTERNAL_CURL=ON to rebuild
  # a curl already installed in the depends prefix.
  option(JUSTDISCS_MINIMAL_CURL "Build curl without HTTP/2 and Brotli?" ON)
  # Kept on purpose: MicroHttpd (JSON-RPC over HTTP), MDNS (zeroconf discovery).
endif()

# FFmpeg cut down to DVD-Video and Blu-ray formats plus what the GUI, sounds
# and video filters use. Needs -DENABLE_INTERNAL_FFMPEG=ON to rebuild an FFmpeg
# that is already installed in the depends prefix.
option(JUSTDISCS_DVD_FFMPEG "Build FFmpeg with only the components disc playback needs?" ON)
if(JUSTDISCS_DVD_FFMPEG)
  set(FFMPEG_EXTRA_FLAGS
      "--disable-everything --enable-protocol=file \
--enable-demuxer=mpegps,mpegvideo,ac3,dts,wav,pcm_s16be,mjpeg,gif,apng,image_png_pipe,image_jpeg_pipe,image_webp_pipe \
--enable-hwaccel=mpeg1_videotoolbox,mpeg2_videotoolbox \
--enable-decoder=mpeg1video,mpeg2video,ac3,eac3,dca,mp1,mp2,mp3,pcm_dvd,pcm_s16le,pcm_s16be,pcm_s24le,pcm_u8,pcm_f32le,dvdsub,png,apng,mjpeg,gif,webp \
--enable-parser=mpegvideo,mpegaudio,ac3,dca,dvdsub,dvd_nav,png,mjpeg,gif,webp \
--enable-encoder=ac3,eac3,mjpeg,png \
--enable-bsf=extract_extradata \
--enable-filter=buffer,buffersink,abuffer,abuffersink,atempo,aresample,aformat,format,scale,bwdif,yadif,transpose,hflip,vflip")
  if(NOT DEFINED ENABLE_BLURAY OR ENABLE_BLURAY)
    string(APPEND FFMPEG_EXTRA_FLAGS
           " --enable-demuxer=mpegts \
--enable-hwaccel=h264_videotoolbox,hevc_videotoolbox \
--enable-decoder=h264,hevc,vc1,pcm_bluray,truehd,mlp,pgssub \
--enable-parser=h264,hevc,vc1,mlp")
  endif()
endif()
