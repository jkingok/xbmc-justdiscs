/*
 *  Copyright (C) 2019- Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#import "LibInputRemote.h"

#include "ServiceBroker.h"
#include "application/ApplicationComponents.h"
#include "application/ApplicationPlayer.h"
#include "input/actions/Action.h"
#include "input/actions/ActionIDs.h"
#include "messaging/ApplicationMessenger.h"
#include "utils/log.h"
#import "windowing/tvos/WinSystemTVOS.h"

#import "platform/darwin/tvos/XBMCController.h"
#import "platform/darwin/tvos/input/LibInputHandler.h"
#import "platform/darwin/tvos/input/LibInputSettings.h"

#import <Foundation/Foundation.h>
#import <GameController/GameController.h>
#import <UIKit/UIEvent.h>

namespace
{
int GetHoldKeyId(int keyId)
{
  switch (keyId)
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

@implementation TVOSLibInputRemote

@synthesize siriRemoteIdleState = m_siriRemoteIdleState;

// Default Timer values (seconds)
NSTimeInterval REPEATED_KEYPRESS_DELAY_S = 0.50;
NSTimeInterval REPEATED_KEYPRESS_PAUSE_S = 0.05;

// The system may report a play/pause press once more after the button was released (seconds)
NSTimeInterval PLAYPAUSE_AFTER_HOLD_S = 1.0;

- (instancetype)init
{
  self = [super init];
  if (!self)
    return nil;

  [[NSNotificationCenter defaultCenter] addObserver:self
                                           selector:@selector(controllerDidConnect:)
                                               name:GCControllerDidConnectNotification
                                             object:nil];
  for (GCController* controller in GCController.controllers)
    [self watchPlayPause:controller];

  return self;
}

#pragma mark - Siri remote play/pause hold

- (void)controllerDidConnect:(NSNotification*)notification
{
  [self watchPlayPause:notification.object];
}

// While something plays, tvOS keeps the play/pause button to itself and sends only a remote
// control event, so that a hold is seen only through the game controller interface
- (void)watchPlayPause:(GCController*)controller
{
  if (controller.extendedGamepad || !controller.microGamepad)
    return;

  controller.microGamepad.buttonX.pressedChangedHandler =
      ^(GCControllerButtonInput* button, float value, BOOL pressed) {
        CLog::Log(LOGDEBUG, "Input: Siri remote play/pause {}", pressed ? "down" : "up");
        [NSObject cancelPreviousPerformRequestsWithTarget:self
                                                 selector:@selector(playPauseHeld)
                                                   object:nil];
        if (pressed)
        {
          [g_xbmcController.inputHandler showPress:12 action:""];
          [self performSelector:@selector(playPauseHeld) withObject:nil afterDelay:HOLD_DELAY_S];
        }
        else
          [self playPauseReleased];
      };
}

- (void)playPauseHeld
{
  if (m_playPauseHeld)
    return;
  m_playPauseHeld = true;

  CLog::Log(LOGDEBUG, "Input: Siri remote play/pause long press (id: 20)");
  [g_xbmcController.inputHandler sendButtonPressed:20];
  [self startSiriRemoteIdleTimer];
}

- (void)playPauseReleased
{
  if (!m_playPauseHeld)
    return;
  m_playPauseHeld = false;
  m_playPauseHoldEnd = [NSDate date];
}

- (bool)isPlayPauseFromHold
{
  return m_playPauseHeld ||
         (m_playPauseHoldEnd && -m_playPauseHoldEnd.timeIntervalSinceNow < PLAYPAUSE_AFTER_HOLD_S);
}

#pragma mark - Siri remote idle timer

- (void)startSiriRemoteIdleTimer
{
  m_siriRemoteIdleState = false;

  if (m_siriRemoteIdleTimer != nil)
    [self stopSiriRemoteIdleTimer];
  if (g_xbmcController.inputHandler.inputSettings.siriRemoteIdleTimerEnabled)
  {
    auto fireDate = [NSDate dateWithTimeIntervalSinceNow:g_xbmcController.inputHandler.inputSettings
                                                             .siriRemoteIdleTime];
    auto timer = [[NSTimer alloc] initWithFireDate:fireDate
                                          interval:0.0
                                            target:self
                                          selector:@selector(setSiriRemoteIdleState)
                                          userInfo:nil
                                           repeats:NO];

    [[NSRunLoop currentRunLoop] addTimer:timer forMode:NSDefaultRunLoopMode];
    m_siriRemoteIdleTimer = timer;
  }
}

- (void)stopSiriRemoteIdleTimer
{
  [m_siriRemoteIdleTimer invalidate];
  m_siriRemoteIdleTimer = nil;
  m_siriRemoteIdleState = false;
}

- (void)setSiriRemoteIdleState
{
  m_siriRemoteIdleState = true;
}

#pragma mark - key press auto-repeat methods

- (void)startKeyPressTimer:(int)keyId
{
  [self startKeyPressTimer:keyId clickTime:REPEATED_KEYPRESS_PAUSE_S];
}

- (void)startKeyPressTimer:(int)keyId clickTime:(NSTimeInterval)interval
{
  if (m_pressAutoRepeatTimer != nil)
    [self stopKeyPressTimer];

  const int holdKeyId = GetHoldKeyId(keyId);
  if (holdKeyId != 0 && [g_xbmcController.inputHandler isButtonMapped:holdKeyId])
    m_waitingKeyId = keyId;
  else
    [g_xbmcController.inputHandler sendButtonPressed:keyId];

  NSNumber* number = @(keyId);
  auto fireDate = [NSDate dateWithTimeIntervalSinceNow:m_waitingKeyId != 0
                                                         ? HOLD_DELAY_S
                                                         : REPEATED_KEYPRESS_DELAY_S];

  // schedule repeated timer which starts after REPEATED_KEYPRESS_DELAY_S
  // and fires every REPEATED_KEYPRESS_PAUSE_S
  auto timer = [[NSTimer alloc] initWithFireDate:fireDate
                                        interval:interval
                                          target:self
                                        selector:@selector(keyPressTimerCallback:)
                                        userInfo:number
                                         repeats:YES];

  // schedule the timer to the runloop
  [[NSRunLoop currentRunLoop] addTimer:timer forMode:NSDefaultRunLoopMode];
  m_pressAutoRepeatTimer = timer;
}

- (void)stopKeyPressTimer
{
  [m_pressAutoRepeatTimer invalidate];
  m_pressAutoRepeatTimer = nil;

  if (m_waitingKeyId != 0)
  {
    const int keyId = m_waitingKeyId;
    m_waitingKeyId = 0;
    [g_xbmcController.inputHandler sendButtonPressed:keyId];
  }
}

- (void)keyPressTimerCallback:(NSTimer*)theTimer
{
  if (m_waitingKeyId != 0)
  {
    const int holdKeyId = GetHoldKeyId(m_waitingKeyId);
    m_waitingKeyId = 0;
    [self stopKeyPressTimer];
    CLog::Log(LOGDEBUG, "Input: Siri remote hold (id: {})", holdKeyId);
    [g_xbmcController.inputHandler sendButtonPressed:holdKeyId];
    return;
  }

  // if queue is empty - skip this timer event before letting it process
  CWinSystemTVOS* winSystem(dynamic_cast<CWinSystemTVOS*>(CServiceBroker::GetWinSystem()));
  if (!winSystem->GetQueueSize())
    [g_xbmcController.inputHandler sendButtonPressed:[theTimer.userInfo intValue]];
}

#pragma mark - remoteControlEventwith

- (void)remoteControlEvent:(UIEvent*)receivedEvent
{
  switch (receivedEvent.subtype)
  {
    case UIEventSubtypeRemoteControlTogglePlayPause:
      if ([self isPlayPauseFromHold])
        break;
      [g_xbmcController.inputHandler showPress:12 action:"PlayPause"];
      CServiceBroker::GetAppMessenger()->PostMsg(
          TMSG_GUI_ACTION, WINDOW_INVALID, -1,
          static_cast<void*>(new CAction(ACTION_PLAYER_PLAYPAUSE)));
      break;
    case UIEventSubtypeRemoteControlPlay:
      if ([self isPlayPauseFromHold])
        break;
      [g_xbmcController.inputHandler sendButtonPressed:13];
      break;
    case UIEventSubtypeRemoteControlPause:
      if ([self isPlayPauseFromHold])
        break;
      [g_xbmcController.inputHandler sendButtonPressed:14];
      break;
    case UIEventSubtypeRemoteControlStop:
      [g_xbmcController.inputHandler sendButtonPressed:15];
      break;
    case UIEventSubtypeRemoteControlNextTrack:
      [g_xbmcController.inputHandler sendButtonPressed:16];
      break;
    case UIEventSubtypeRemoteControlPreviousTrack:
      [g_xbmcController.inputHandler sendButtonPressed:17];
      break;
    case UIEventSubtypeRemoteControlBeginSeekingForward:
      [g_xbmcController.inputHandler sendButtonPressed:18];
      break;
    case UIEventSubtypeRemoteControlBeginSeekingBackward:
      [g_xbmcController.inputHandler sendButtonPressed:19];
      break;
    case UIEventSubtypeRemoteControlEndSeekingForward:
    case UIEventSubtypeRemoteControlEndSeekingBackward:
    {
      const auto& components = CServiceBroker::GetAppComponents();
      const auto appPlayer = components.GetComponent<CApplicationPlayer>();
      // restore to normal playback speed.
      if (appPlayer->IsPlaying() && !appPlayer->IsPaused())
        CServiceBroker::GetAppMessenger()->PostMsg(
            TMSG_GUI_ACTION, WINDOW_INVALID, -1,
            static_cast<void*>(new CAction(ACTION_PLAYER_PLAY)));
      break;
    }
    default:
      break;
  }
  // start remote timeout
  [self startSiriRemoteIdleTimer];
}

@end
