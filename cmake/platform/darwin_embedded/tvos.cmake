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

include(${CMAKE_SOURCE_DIR}/cmake/scripts/darwin_embedded/JustDiscs.cmake)
