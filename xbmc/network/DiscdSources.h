/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#pragma once

#include "threads/Thread.h"

/*!
 * \brief Shows each discd on the local network as a video and a music source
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

private:
  void Process() override;
};
