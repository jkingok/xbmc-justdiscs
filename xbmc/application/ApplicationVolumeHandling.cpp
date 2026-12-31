/*
 *  Copyright (C) 2005-2018 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#include "ApplicationVolumeHandling.h"

#include "ServiceBroker.h"
#include "application/ApplicationComponents.h"
#include "application/ApplicationPlayer.h"
#include "cores/AudioEngine/Interfaces/AE.h"
#include "dialogs/GUIDialogVolumeBar.h"
#include "guilib/GUIComponent.h"
#include "guilib/GUIMessage.h"
#include "guilib/GUIWindowManager.h"
#include "guilib/WindowIDs.h"
#include "input/actions/Action.h"
#include "input/actions/ActionIDs.h"
#include "interfaces/AnnouncementManager.h"
#include "music/tags/ReplayGain.h"
#include "peripherals/Peripherals.h"
#include "settings/Settings.h"
#include "settings/SettingsComponent.h"
#include "settings/lib/Setting.h"
#include "utils/XMLUtils.h"

#include <cmath>

#include <tinyxml.h>

float CApplicationVolumeHandling::GetVolumePercent() const
{
  // converts the hardware volume to a percentage
  return m_volumeLevel * 100.0f;
}

float CApplicationVolumeHandling::GetVolumeRatio() const
{
  return m_volumeLevel;
}

void CApplicationVolumeHandling::SetHardwareVolume(float)
{
  // JustDiscs plays at full level, the volume belongs to the TV or receiver
  m_volumeLevel = VOLUME_MAXIMUM;

  IAE* ae = CServiceBroker::GetActiveAE();
  if (ae)
    ae->SetVolume(m_volumeLevel);
}

void CApplicationVolumeHandling::VolumeChanged()
{
  // Temporary: JSON-RPC v14 announces the volume and the mute together; with JSON-RPC v15 only
  // the one that changed is given.
  CServiceBroker::GetAnnouncementManager()->Announce(
      ANNOUNCEMENT::PlayerEvent{ANNOUNCEMENT::EVENT::PLAYER::PropertiesChanged{
          .volume = static_cast<int>(std::lroundf(GetVolumePercent())), .muted = m_muted}});

  auto& components = CServiceBroker::GetAppComponents();
  const auto appPlayer = components.GetComponent<CApplicationPlayer>();
  // if player has volume control, set it.
  if (appPlayer)
  {
    appPlayer->SetVolume(m_volumeLevel);
    appPlayer->SetMute(m_muted);
  }
}

void CApplicationVolumeHandling::ShowVolumeBar(const CAction* action)
{
  const auto& wm = CServiceBroker::GetGUI()->GetWindowManager();
  auto* volumeBar = wm.GetWindow<CGUIDialogVolumeBar>(WINDOW_DIALOG_VOLUME_BAR);
  if (volumeBar != nullptr && volumeBar->IsVolumeBarEnabled())
  {
    volumeBar->Open();
    if (action)
      volumeBar->OnAction(*action);
  }
}

bool CApplicationVolumeHandling::IsMuted() const
{
  if (CServiceBroker::GetPeripherals().IsMuted())
    return true;
  IAE* ae = CServiceBroker::GetActiveAE();
  if (ae)
    return ae->IsMuted();
  return true;
}

void CApplicationVolumeHandling::ToggleMute(void)
{
  if (m_muted)
    UnMute();
  else
    Mute();
}

void CApplicationVolumeHandling::SetMute(bool mute)
{
  if (m_muted != mute)
  {
    ToggleMute();
  }
}

void CApplicationVolumeHandling::Mute()
{
  // Only a TV or receiver can be muted, over CEC
  CServiceBroker::GetPeripherals().Mute();
}

void CApplicationVolumeHandling::UnMute()
{
  if (CServiceBroker::GetPeripherals().UnMute())
    return;

  IAE* ae = CServiceBroker::GetActiveAE();
  if (ae)
    ae->SetMute(false);
  m_muted = false;
  VolumeChanged();
}

void CApplicationVolumeHandling::SetVolume(float iValue, bool isPercentage)
{
  float hardwareVolume = iValue;

  if (isPercentage)
    hardwareVolume /= 100.0f;

  SetHardwareVolume(hardwareVolume);
  VolumeChanged();
}

void CApplicationVolumeHandling::CacheReplayGainSettings(const CSettings& settings)
{
  // initialize m_replayGainSettings
  m_replayGainSettings.m_type =
      static_cast<ReplayGain::Type>(settings.GetInt(CSettings::SETTING_MUSICPLAYER_REPLAYGAINTYPE));
  m_replayGainSettings.m_preAmp =
      static_cast<float>(settings.GetNumber(CSettings::SETTING_MUSICPLAYER_REPLAYGAINPREAMP));
  m_replayGainSettings.m_noGainPreAmp =
      static_cast<float>(settings.GetNumber(CSettings::SETTING_MUSICPLAYER_REPLAYGAINNOGAINPREAMP));
  m_replayGainSettings.m_avoidClipping =
      settings.GetBool(CSettings::SETTING_MUSICPLAYER_REPLAYGAINAVOIDCLIPPING);
}

bool CApplicationVolumeHandling::Load(const TiXmlNode* settings)
{
  // A level saved by an earlier version is ignored
  return settings != nullptr;
}

bool CApplicationVolumeHandling::Save(TiXmlNode* settings) const
{
  if (!settings)
    return false;

  TiXmlElement volumeNode("audio");
  TiXmlNode* audioNode = settings->InsertEndChild(volumeNode);
  if (!audioNode)
    return false;

  XMLUtils::SetBoolean(audioNode, "mute", m_muted);
  XMLUtils::SetFloat(audioNode, "fvolumelevel", m_volumeLevel);

  return true;
}

void CApplicationVolumeHandling::OnSettingChanged(const std::shared_ptr<const CSetting>& setting)
{
  const std::string& settingId = setting->GetId();

  if (settingId == CSettings::SETTING_MUSICPLAYER_REPLAYGAINTYPE)
    m_replayGainSettings.m_type =
        static_cast<ReplayGain::Type>(static_cast<const CSettingInt&>(*setting).GetValue());
  else if (settingId == CSettings::SETTING_MUSICPLAYER_REPLAYGAINPREAMP ||
           settingId == CSettings::SETTING_MUSICPLAYER_REPLAYGAINNOGAINPREAMP)
  {
    const float gain{static_cast<float>(static_cast<const CSettingNumber&>(*setting).GetValue())};

    // 0 dB gain value needs to be exactly 0 to avoid unwanted sign flips
    if (gain != 0.0f && (std::abs(gain) < 0.01f))
    {
      CServiceBroker::GetSettingsComponent()->GetSettings()->SetNumber(settingId, 0.0);
      return;
    }
    if (settingId == CSettings::SETTING_MUSICPLAYER_REPLAYGAINPREAMP)
      m_replayGainSettings.m_preAmp = gain;
    else
      m_replayGainSettings.m_noGainPreAmp = gain;
  }
  else if (settingId == CSettings::SETTING_MUSICPLAYER_REPLAYGAINAVOIDCLIPPING)
    m_replayGainSettings.m_avoidClipping = static_cast<const CSettingBool&>(*setting).GetValue();
}

bool CApplicationVolumeHandling::OnAction(const CAction& action)
{
  switch (action.GetID())
  {
    case ACTION_MUTE:
      ToggleMute();
      return true;

    case ACTION_TOGGLE_DIGITAL_ANALOG:
      TogglePassthrough();
      return true;

    case ACTION_VOLUME_UP:
    case ACTION_VOLUME_DOWN:
    case ACTION_VOLUME_SET:
      return true;

    default:
      return false;
  }
}

void CApplicationVolumeHandling::TogglePassthrough()
{
  const auto settings{CServiceBroker::GetSettingsComponent()->GetSettings()};
  settings->SetBool(CSettings::SETTING_AUDIOOUTPUT_PASSTHROUGH,
                    !settings->GetBool(CSettings::SETTING_AUDIOOUTPUT_PASSTHROUGH));

  auto& windowManager{CServiceBroker::GetGUI()->GetWindowManager()};
  if (windowManager.GetActiveWindow() == WINDOW_SETTINGS_SYSTEM)
  {
    CGUIMessage msg(GUI_MSG_WINDOW_INIT, 0, 0, WINDOW_INVALID, windowManager.GetActiveWindow());
    windowManager.SendMessage(msg);
  }
}
