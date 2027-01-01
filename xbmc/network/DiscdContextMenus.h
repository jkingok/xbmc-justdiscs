/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#pragma once

#include "ContextMenuItem.h"

#include <memory>

namespace CONTEXTMENU
{

/*!
 * \brief Opens the music video of a song from discd in the YouTube app
 */
struct CPlayRealVideo : CStaticContextMenuAction
{
  CPlayRealVideo() : CStaticContextMenuAction(49012) {} // Play the real video
  bool IsVisible(const CFileItem& item) const override;
  bool Execute(const std::shared_ptr<CFileItem>& item) const override;
};

} // namespace CONTEXTMENU
