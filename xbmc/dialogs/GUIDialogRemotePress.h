/*
 *  Copyright (C) 2027 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#pragma once

#include "guilib/GUIDialog.h"

#include <string>

/*!
 * \brief Names the remote button that was pressed, and what it did, for a moment
 */
class CGUIDialogRemotePress : public CGUIDialog
{
public:
  CGUIDialogRemotePress();
  ~CGUIDialogRemotePress() override = default;

  bool OnMessage(CGUIMessage& message) override;

  /*!
   * \brief Show a press. Can be called from any thread.
   * \param button a name known to the skin variable RemotePressButtonVar
   * \param press hold, twice, or empty for a short press
   * \param action the keymap action, or empty while the button has only gone down
   */
  static void Show(const std::string& button, const std::string& press, const std::string& action);
};
