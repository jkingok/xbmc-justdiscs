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

# JustDiscs: a DVD-ISO-over-HTTP player. These only pre-seed the cache, so any
# of them can still be turned back on with -DENABLE_<NAME>=ON for bisecting.
option(JUSTDISCS_MINIMAL "Default to the minimal JustDiscs feature set?" ON)
if(JUSTDISCS_MINIMAL)
  # Masters are decrypted ISOs; no CSS.
  set(ENABLE_DVDCSS OFF CACHE BOOL "Enable libdvdcss support?")
  # DVD only, from HTTP: no Blu-ray, optical drives or other network filesystems.
  set(ENABLE_BLURAY OFF CACHE STRING "Enable Bluray?")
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
  # No Python add-ons. (tools/depends still builds python3 until this is proven
  # on device; then exclude python3 and pythonmodule-* there too.)
  set(ENABLE_PYTHON OFF CACHE BOOL "Enable python support?")
  # Kept on purpose: MicroHttpd (JSON-RPC over HTTP), MDNS (zeroconf discovery).
endif()
