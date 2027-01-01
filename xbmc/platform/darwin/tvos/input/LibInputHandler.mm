/*
 *  Copyright (C) 2019- Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#import "LibInputHandler.h"

#include "ServiceBroker.h"
#include "application/ApplicationComponents.h"
#include "application/ApplicationPowerHandling.h"
#include "dialogs/GUIDialogRemotePress.h"
#include "guilib/GUIComponent.h"
#include "guilib/GUIWindowManager.h"
#include "input/InputManager.h"
#include "input/keymaps/remote/CustomControllerTranslator.h"
#include "utils/log.h"

#import "platform/darwin/tvos/input/LibInputRemote.h"
#import "platform/darwin/tvos/input/LibInputSettings.h"
#import "platform/darwin/tvos/input/LibInputTouch.h"

#include <map>
#include <utility>

@implementation TVOSLibInputHandler

@synthesize inputRemote;
@synthesize inputSettings;
@synthesize inputTouch;

#pragma mark - internal key press methods

//! @Todo: factor out siriremote customcontroller to a setting?
// allow to select multiple customcontrollers via setting list?
- (void)sendButtonPressed:(int)buttonId
{
  int actionID;
  std::string actionName;

  // Translate using custom controller translator.
  if (CServiceBroker::GetInputManager().TranslateCustomControllerString(
          CServiceBroker::GetGUI()->GetWindowManager().GetActiveWindowOrDialog(), "SiriRemote",
          buttonId, actionID, actionName))
  {
    // break screensaver
    auto& components = CServiceBroker::GetAppComponents();
    const auto appPower = components.GetComponent<CApplicationPowerHandling>();
    appPower->ResetSystemIdleTimer();
    appPower->ResetScreenSaver();

    // in case we wokeup the screensaver or screen - eat that action...
    if (appPower->WakeUpScreenSaverAndDPMS())
      return;
    [self showPress:buttonId action:actionName];
    CServiceBroker::GetInputManager().QueueAction(CAction(actionID, 1.0f, 0.0f, actionName));
  }
  else
  {
    CLog::Log(LOGDEBUG, "ERROR mapping customcontroller action. CustomController: {} {}",
              "SiriRemote", buttonId);
  }
}

- (void)showPress:(int)buttonId action:(const std::string&)action
{
  static const std::map<int, std::pair<const char*, const char*>> buttons = {
      {1, {"up", ""}},
      {2, {"down", ""}},
      {3, {"left", ""}},
      {4, {"right", ""}},
      {5, {"centre", ""}},
      {6, {"back", ""}},
      {7, {"centre", "hold"}},
      {12, {"playpause", ""}},
      {13, {"play", ""}},
      {14, {"pause", ""}},
      {15, {"stop", ""}},
      {16, {"next", ""}},
      {17, {"previous", ""}},
      {18, {"forward", ""}},
      {19, {"rewind", ""}},
      {20, {"playpause", "hold"}},
      {21, {"playpause", "twice"}},
      {27, {"channelup", ""}},
      {28, {"channeldown", ""}},
      {29, {"up", "hold"}},
      {30, {"down", "hold"}},
  };
  if (const auto it = buttons.find(buttonId); it != buttons.end())
    CGUIDialogRemotePress::Show(it->second.first, it->second.second, action);
}

- (BOOL)isButtonMapped:(int)buttonId
{
  int actionID;
  std::string actionName;
  return CServiceBroker::GetInputManager().TranslateCustomControllerString(
      CServiceBroker::GetGUI()->GetWindowManager().GetActiveWindowOrDialog(), "SiriRemote",
      buttonId, actionID, actionName);
}

- (instancetype)init
{
  self = [super init];
  if (!self)
    return nil;

  inputRemote = [TVOSLibInputRemote new];
  inputSettings = [TVOSLibInputSettings new];
  inputTouch = [TVOSLibInputTouch new];

  return self;
}

@end
