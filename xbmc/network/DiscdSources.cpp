/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#include "DiscdSources.h"

#include "GUIUserMessages.h"
#include "MediaSource.h"
#include "ServiceBroker.h"
#include "URL.h"
#include "guilib/GUIComponent.h"
#include "guilib/GUIMessage.h"
#include "guilib/GUIMessageIDs.h"
#include "guilib/GUIWindowManager.h"
#include "interfaces/AnnouncementManager.h"
#include "messaging/ApplicationMessenger.h"
#include "network/ZeroconfBrowser.h"
#include "settings/MediaSourceSettings.h"
#include "utils/StringUtils.h"
#include "utils/URIUtils.h"
#include "utils/log.h"

#include <algorithm>
#include <chrono>
#include <map>
#include <memory>
#include <string>
#include <vector>

using namespace std::chrono_literals;
using KODI::MEDIA::MediaSection;

namespace
{
const std::string SERVICE_TYPE{"_discrevival._tcp."};
constexpr auto POLL_INTERVAL{5s};

using Sources = std::map<std::string, std::string>; // name, path

struct Update
{
  KODI::MESSAGING::ThreadMessageCallback message;
  Sources found;
};

std::string GetPath(const CZeroconfBrowser::ZeroconfService& service)
{
  // A name keeps resume points and library entries valid when the address changes
  std::string host{service.GetHostname()};
  StringUtils::TrimRight(host, ".");
  if (!StringUtils::EndsWithNoCase(host, ".local"))
    host = service.GetIP();

  const auto& records{service.GetTxtRecords()};
  const auto record{records.find("path")};
  std::string folder{record != records.end() ? record->second : "/discs"};
  StringUtils::TrimLeft(folder, "/");
  URIUtils::AddSlashAtEnd(folder);

  CURL url;
  url.SetProtocol("dav");
  url.SetHostName(host);
  url.SetPort(service.GetPort());
  url.SetFileName(folder);
  return url.Get();
}

// Runs on the application thread, which owns the list of sources
void Apply(void* userptr)
{
  const std::unique_ptr<Update> update{static_cast<Update*>(userptr)};
  static Sources added;

  auto& settings{CMediaSourceSettings::GetInstance()};
  bool changed{false};
  for (const MediaSection section : {MediaSection::VIDEO, MediaSection::MUSIC})
  {
    for (const auto& [name, path] : added)
    {
      const auto it{update->found.find(name)};
      if (it == update->found.end() || it->second != path)
        changed |= settings.DeleteSource(section, name, path, true);
    }

    // Loading a profile clears the sources, so check them each time
    for (const auto& [name, path] : update->found)
    {
      if (std::ranges::any_of(settings.GetSources(section), [&path](const CMediaSource& source)
                              { return source.strPath == path; }))
        continue;

      CMediaSource source;
      source.FromNameAndPaths(name, {path});
      source.m_ignore = true;
      changed |= settings.AddShare(section, source);
    }
  }
  added = std::move(update->found);

  if (changed)
  {
    CLog::Log(LOGINFO, "CDiscdSources: {} found on the network", added.size());
    CServiceBroker::GetAnnouncementManager()->Announce(
        ANNOUNCEMENT::SourcesEvent{ANNOUNCEMENT::EVENT::SOURCES::Updated{"sources://"}});
    if (CGUIComponent * gui{CServiceBroker::GetGUI()})
    {
      CGUIMessage msg(GUI_MSG_NOTIFY_ALL, 0, 0, GUI_MSG_UPDATE_SOURCES);
      gui->GetWindowManager().SendThreadMessage(msg);
    }
  }
}
} // namespace

CDiscdSources::CDiscdSources() : CThread("DiscdSources")
{
}

CDiscdSources::~CDiscdSources()
{
  Stop();
}

void CDiscdSources::Start()
{
  if (!IsRunning())
    Create();
}

void CDiscdSources::Stop()
{
  StopThread();
}

void CDiscdSources::Process()
{
  CZeroconfBrowser* browser{CZeroconfBrowser::GetInstance()};
  browser->AddServiceType(SERVICE_TYPE);
  browser->Start();

  Sources known;
  while (!m_bStop)
  {
    Sources found;
    for (auto& service : browser->GetFoundServices())
    {
      if (service.GetType() != SERVICE_TYPE)
        continue;

      const auto it{known.find(service.GetName())};
      if (it != known.end())
        found.insert(*it);
      else if (browser->ResolveService(service))
        found.emplace(service.GetName(), GetPath(service));
    }
    known = found;

    auto* update{new Update{{}, std::move(found)}};
    update->message = {&Apply, update};
    CServiceBroker::GetAppMessenger()->PostMsg(TMSG_CALLBACK, -1, -1,
                                               static_cast<void*>(&update->message));
    CThread::Sleep(POLL_INTERVAL);
  }
}
