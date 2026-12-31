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
#include "guilib/GUIComponent.h"
#include "guilib/GUIWindowManager.h"
#include "input/InputManager.h"
#include "input/keymaps/remote/CustomControllerTranslator.h"
#include "utils/log.h"

#import "platform/darwin/tvos/input/LibInputRemote.h"
#import "platform/darwin/tvos/input/LibInputSettings.h"
#import "platform/darwin/tvos/input/LibInputTouch.h"

namespace
{
constexpr NSTimeInterval DOUBLE_PRESS_S = 0.35;

int GetDoublePressId(int buttonId)
{
  switch (buttonId)
  {
    case 1: // up
      return 29;
    case 2: // down
      return 30;
    default:
      return 0;
  }
}
} // namespace

@implementation TVOSLibInputHandler
{
  int m_waitingButtonId;
}

@synthesize inputRemote;
@synthesize inputSettings;
@synthesize inputTouch;

#pragma mark - internal key press methods

//! @Todo: factor out siriremote customcontroller to a setting?
// allow to select multiple customcontrollers via setting list?
- (void)sendButtonPressed:(int)buttonId
{
  if (m_waitingButtonId != 0)
  {
    const int waitingButtonId = m_waitingButtonId;
    [NSObject cancelPreviousPerformRequestsWithTarget:self
                                             selector:@selector(sendWaitingButton)
                                               object:nil];
    if (waitingButtonId == buttonId)
    {
      m_waitingButtonId = 0;
      CLog::Log(LOGDEBUG, "Input: Siri remote double press (id: {})", GetDoublePressId(buttonId));
      [self translateButton:GetDoublePressId(buttonId)];
      return;
    }
    [self sendWaitingButton];
  }

  if ([self hasDoublePress:buttonId])
  {
    m_waitingButtonId = buttonId;
    [self performSelector:@selector(sendWaitingButton) withObject:nil afterDelay:DOUBLE_PRESS_S];
    return;
  }

  [self translateButton:buttonId];
}

// A button that is held down must not count as pressed twice
- (void)sendButtonRepeated:(int)buttonId
{
  if (![self hasDoublePress:buttonId])
    [self sendButtonPressed:buttonId];
}

- (void)sendWaitingButton
{
  const int buttonId = m_waitingButtonId;
  m_waitingButtonId = 0;
  [self translateButton:buttonId];
}

- (BOOL)hasDoublePress:(int)buttonId
{
  const int doublePressId = GetDoublePressId(buttonId);
  int actionID;
  std::string actionName;
  return doublePressId != 0 &&
         CServiceBroker::GetInputManager().TranslateCustomControllerString(
             CServiceBroker::GetGUI()->GetWindowManager().GetActiveWindowOrDialog(), "SiriRemote",
             doublePressId, actionID, actionName);
}

- (void)translateButton:(int)buttonId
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
    CServiceBroker::GetInputManager().QueueAction(CAction(actionID, 1.0f, 0.0f, actionName));
  }
  else
  {
    CLog::Log(LOGDEBUG, "ERROR mapping customcontroller action. CustomController: {} {}",
              "SiriRemote", buttonId);
  }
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
