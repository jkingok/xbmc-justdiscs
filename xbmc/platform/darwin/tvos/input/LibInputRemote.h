/*
 *  Copyright (C) 2019- Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#import <Foundation/NSTimer.h>
#import <UIKit/UIEvent.h>

// How long a button is held before it counts as a hold (seconds)
constexpr NSTimeInterval HOLD_DELAY_S = 0.35;

@interface TVOSLibInputRemote : NSObject
{
  NSTimer* m_pressAutoRepeatTimer;
  NSTimer* m_siriRemoteIdleTimer;
  bool m_playPauseHeld;
  NSDate* m_playPauseHoldEnd;
  int m_waitingKeyId; // sent on release, unless the key is held
}

@property(nonatomic) bool siriRemoteIdleState;

- (void)playPauseHeld;
- (void)playPauseReleased;

- (void)startSiriRemoteIdleTimer;
- (void)stopSiriRemoteIdleTimer;
- (void)setSiriRemoteIdleState;
- (void)startKeyPressTimer:(int)keyId;
- (void)startKeyPressTimer:(int)keyId clickTime:(NSTimeInterval)interval;
- (void)stopKeyPressTimer;
- (void)keyPressTimerCallback:(NSTimer*)theTimer;
- (void)remoteControlEvent:(UIEvent*)receivedEvent;

@end
