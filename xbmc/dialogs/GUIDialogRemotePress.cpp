/*
 *  Copyright (C) 2027 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#include "GUIDialogRemotePress.h"

#include "ServiceBroker.h"
#include "guilib/GUIComponent.h"
#include "guilib/GUIMessage.h"
#include "guilib/GUIWindowManager.h"
#include "input/WindowTranslator.h"
#include "settings/Settings.h"
#include "settings/SettingsComponent.h"
#include "utils/Variant.h"

#include <set>

namespace
{
constexpr unsigned int DISPLAY_TIME_MS = 1500;

const std::set<std::string, std::less<>> NAVIGATION_BUTTONS = {
    "up", "down", "left", "right", "centre", "back", "channelup", "channeldown"};
}

CGUIDialogRemotePress::CGUIDialogRemotePress()
  : CGUIDialog(WINDOW_DIALOG_REMOTE_PRESS, "DialogRemotePress.xml", DialogModalityType::MODELESS)
{
  SetLoadType(LOAD_ON_GUI_INIT);
}

bool CGUIDialogRemotePress::OnMessage(CGUIMessage& message)
{
  if (message.GetMessage() == GUI_MSG_LABEL_SET)
  {
    SetProperty("button", message.GetStringParam(0));
    SetProperty("press", message.GetStringParam(1));
    SetProperty("action", message.GetStringParam(2));
    SetAutoClose(DISPLAY_TIME_MS);
    Open();
    return true;
  }
  return CGUIDialog::OnMessage(message);
}

void CGUIDialogRemotePress::Show(const std::string& button,
                                 const std::string& press,
                                 const std::string& action)
{
  if (!CServiceBroker::GetSettingsComponent()->GetSettings()->GetBool(
          CSettings::SETTING_INPUT_SHOWREMOTEPRESSES))
    return;

  CGUIWindowManager& windowManager = CServiceBroker::GetGUI()->GetWindowManager();

  // Lists, controls and disc menus show a press by themselves
  const int window = CWindowTranslator::GetVirtualWindow(windowManager.GetActiveWindowOrDialog());
  if (NAVIGATION_BUTTONS.contains(button) && window != WINDOW_FULLSCREEN_VIDEO &&
      window != WINDOW_FULLSCREEN_MUSICVIDEO && window != WINDOW_VISUALISATION)
    return;

  CGUIMessage message(GUI_MSG_LABEL_SET, 0, 0);
  message.SetStringParams({button, press, action});
  windowManager.SendThreadMessage(message, WINDOW_DIALOG_REMOTE_PRESS);
}
