/*
*  Copyright (C) 2010-2020 Team Kodi
*  This file is part of Kodi - https://kodi.tv
*
*  SPDX-License-Identifier: GPL-2.0-or-later
*  See LICENSES/README.md for more information.
*/

#pragma once

#include <functional>
#include <string>

class CDarwinEmbedUtils
{
public:
  static const char* GetAppRootFolder(void);
  static bool IsIosSandboxed(void);

#if !defined(TVOS_TOPSHELF)
  // AppStore requires all dylibs to be in .app/Frameworks in framework format
  static std::string GetSharedLibraryPath(const std::string& sharedLibraryPath);

  /*!
   * \brief Open a link in the app that it's for
   * \param onFailure called on the main thread if there's no such app
   */
  static void OpenURL(const std::string& url, std::function<void()> onFailure);
#endif
};
