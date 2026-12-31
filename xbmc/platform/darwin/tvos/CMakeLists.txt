set(SOURCES PreflightHandler.mm
            TVOSDisplayManager.mm
            TVOSEAGLView.mm
            TVOSKeyboardView.mm
            TVOSNSUserDefaults.mm
            TVOSSettingsHandler.mm
            tvosShared.mm
            XBMCController.mm)

set(HEADERS PreflightHandler.h
            TVOSDisplayManager.h
            TVOSEAGLView.h
            TVOSKeyboardView.h
            TVOSNSUserDefaults.h
            TVOSSettingsHandler.h
            tvosShared.h
            XBMCApplication.h
            XBMCController.h)

if(ENABLE_TOPSHELF)
  list(APPEND SOURCES TVOSTopShelf.mm)
  list(APPEND HEADERS TVOSTopShelf.h)
endif()

core_add_library(platform_tvos)
