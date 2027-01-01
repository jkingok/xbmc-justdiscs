/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#pragma once

#include "threads/Thread.h"

#include <string>

/*!
 * \brief Shows what each discd on the local network shares as video and music sources
 *
 * The sources only exist while discd announces itself, and aren't saved.
 */
class CDiscdSources : private CThread
{
public:
  CDiscdSources();
  ~CDiscdSources() override;

  void Start();
  void Stop();

  /*!
   * \brief Whether a discd can be asked which video on YouTube the song in this file has
   */
  static bool KnowsVideoOf(const std::string& file);

private:
  void Process() override;
};
