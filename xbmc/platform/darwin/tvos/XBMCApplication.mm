/*
 *  Copyright (C) 2010-2018 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#import "platform/darwin/tvos/XBMCApplication.h"

#include "ServiceBroker.h"
#include "network/Zeroconf.h"
#include "settings/Settings.h"
#include "settings/SettingsComponent.h"

#import "platform/darwin/NSLogDebugHelpers.h"
#import "platform/darwin/tvos/PreflightHandler.h"
#if defined(HAS_TVOS_TOPSHELF)
#import "platform/darwin/tvos/TVOSTopShelf.h"
#endif
#import "platform/darwin/tvos/XBMCController.h"

#import <AVFoundation/AVFoundation.h>

@implementation XBMCApplicationDelegate

- (XBMCController*)xbmcController
{
  for (UIScene* scene in UIApplication.sharedApplication.connectedScenes)
  {
    if ([scene.delegate isKindOfClass:[XBMCSceneDelegate class]])
      return static_cast<XBMCController*>(
          static_cast<XBMCSceneDelegate*>(scene.delegate).window.rootViewController);
  }
  return nil;
}

#pragma mark - Shutdown Procedures

- (void)applicationWillTerminate:(UIApplication*)application
{
  [self.xbmcController stopAnimation];
}

#pragma mark - Startup Procedures

- (BOOL)application:(UIApplication*)application
    didFinishLaunchingWithOptions:(NSDictionary*)launchOptions
{
  // check if apple removed our Cache folder first
  // this will trigger the restore if there is a backup available
  CPreflightHandler::CheckForRemovedCacheFolder();

  // This needs to run before anything does any CLog::Log calls
  // as they will directly cause guisetting to get accessed/created
  // via debug log settings.
  CPreflightHandler::MigrateUserdataXMLToNSUserDefaults();

  // audio session setup
  auto audioSession = AVAudioSession.sharedInstance;
  NSError* err = nil;
  if (![audioSession setCategory:AVAudioSessionCategoryPlayback error:&err])
    NSLog(@"audioSession setCategory failed: %@", err);

  err = nil;
  if (![audioSession setMode:AVAudioSessionModeMoviePlayback error:&err])
    NSLog(@"audioSession setMode failed: %@", err);

  err = nil;
  if (![audioSession setActive:YES error:&err])
    NSLog(@"audioSession setActive failed: %@", err);

  return YES;
}
@end

@implementation XBMCSceneDelegate
{
  BOOL m_enteredBackground;
}

- (XBMCController*)xbmcController
{
  return static_cast<XBMCController*>(self.window.rootViewController);
}

- (void)handleURLContexts:(NSSet<UIOpenURLContext*>*)URLContexts
{
#if defined(HAS_TVOS_TOPSHELF)
  for (UIOpenURLContext* context in URLContexts)
  {
    NSURL* url = context.URL;
    NSArray* urlComponents = [url.absoluteString componentsSeparatedByString:@"/"];
    NSString* action = urlComponents[2];
    if ([action isEqualToString:@"display"] || [action isEqualToString:@"play"])
      CTVOSTopShelf::GetInstance().HandleTopShelfUrl(url.absoluteString.UTF8String, true);
  }
#endif
}

#pragma mark - Startup Procedures

- (void)scene:(UIScene*)scene
    willConnectToSession:(UISceneSession*)session
                 options:(UISceneConnectionOptions*)connectionOptions
{
  // UI setup
  self.window = [[UIWindow alloc] initWithWindowScene:static_cast<UIWindowScene*>(scene)];
  self.window.rootViewController = [XBMCController new];
  [self.window makeKeyAndVisible];
  [self.xbmcController startAnimation];

  [self handleURLContexts:connectionOptions.URLContexts];
}

- (void)sceneWillEnterForeground:(UIScene*)scene
{
  // Unlike applicationWillEnterForeground, this is also called on first launch
  if (!m_enteredBackground)
    return;
  [self.xbmcController resumeAnimation];
  [self.xbmcController enterForeground];
}

- (void)sceneDidBecomeActive:(UIScene*)scene
{
  CZeroconf::GetInstance()->SetSuspended(false);
}

- (void)scene:(UIScene*)scene openURLContexts:(NSSet<UIOpenURLContext*>*)URLContexts
{
  [self handleURLContexts:URLContexts];
}

#pragma mark - Shutdown Procedures

- (void)sceneWillResignActive:(UIScene*)scene
{
  // The screensaver or another tvOS overlay covers Kodi, maybe until the device sleeps.
  // A service that's still announced then lets other devices wake it, and the TV with it.
  const auto settingsComponent = CServiceBroker::GetSettingsComponent();
  if (settingsComponent && settingsComponent->GetSettings()->GetBool(
                               CSettings::SETTING_SERVICES_SUSPENDZEROCONF))
    CZeroconf::GetInstance()->SetSuspended(true);
}

- (void)sceneDidEnterBackground:(UIScene*)scene
{
  // Occurs when Kodi has been backgrounded
  // (e.g. when user uses remote to go to tvOS homescreen)
  m_enteredBackground = YES;
  [self.xbmcController pauseAnimation];
  [self.xbmcController enterBackground];
}
@end

static void SigPipeHandler(int s)
{
  NSLog(@"We Got a Pipe Signal: %d____________", s);
}

int main(int argc, char* argv[])
{
  @autoreleasepool
  {
    signal(SIGPIPE, SigPipeHandler);

    int retVal = 0;
    @try
    {
      retVal =
          UIApplicationMain(argc, argv, nil, NSStringFromClass([XBMCApplicationDelegate class]));
    }
    @catch (id theException)
    {
      ELOG(@"%@", theException);
    }
    @finally
    {
      ILOG(@"This always happens.");
    }

    return retVal;
  }
}
