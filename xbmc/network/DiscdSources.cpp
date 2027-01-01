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
#include "XBDateTime.h"
#include "addons/AddonManager.h"
#include "addons/Scraper.h"
#include "events/EventLog.h"
#include "events/NotificationEvent.h"
#include "filesystem/CurlFile.h"
#include "filesystem/Directory.h"
#include "guilib/GUIComponent.h"
#include "guilib/GUIMessage.h"
#include "guilib/GUIMessageIDs.h"
#include "guilib/GUIWindowManager.h"
#include "guilib/WindowIDs.h"
#include "interfaces/AnnouncementManager.h"
#include "messaging/ApplicationMessenger.h"
#include "network/ZeroconfBrowser.h"
#include "resources/LocalizeStrings.h"
#include "resources/ResourcesComponent.h"
#include "settings/MediaSourceSettings.h"
#include "threads/CriticalSection.h"
#include "utils/JSONVariantParser.h"
#include "utils/StringUtils.h"
#include "utils/URIUtils.h"
#include "utils/Variant.h"
#include "utils/log.h"
#include "video/VideoDatabase.h"
#include "video/VideoInfoScanner.h"
#include "video/VideoLibraryQueue.h"

#include <algorithm>
#include <chrono>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <string>
#include <vector>

using namespace std::chrono_literals;
using KODI::MEDIA::MediaSection;

namespace
{
const std::string SERVICE_TYPE{"_discrevival._tcp."};
constexpr auto POLL_INTERVAL{5s};
constexpr size_t SHOWN_DRIVES{3}; // as in the skin's Home.xml

using Sources = std::map<std::string, std::string>; // name, path

CCriticalSection songFoldersLock;
std::vector<std::string> songFolders; // discd knows the videos of the songs in them

struct Drive
{
  std::string disc;
  std::string status;
};

// What a discd shares. An older one doesn't say, and has everything in one folder.
struct Shares
{
  Sources videos;
  Sources music;
};

// A line of discd's log, listed at the time discd wrote it
class CDiscdLogEvent : public CNotificationEvent
{
public:
  CDiscdLogEvent(const std::string& name, const std::string& message, int64_t milliseconds)
    : CNotificationEvent(name, message, "DefaultDVDFull.png", EventLevel::Basic),
      m_milliseconds(milliseconds)
  {
  }

  CDateTime GetDateTime() const override
  {
    return CDateTime::FromUTCDateTime(static_cast<time_t>(m_milliseconds / 1000));
  }

  void ToSortable(SortItem& sortable, Field field) const override
  {
    if (field == Field::DATE)
      sortable[Field::DATE] = StringUtils::Format("{:020}", m_milliseconds * 1000);
  }

private:
  int64_t m_milliseconds;
};

// Folders of music videos, and when what's in them last changed
struct MusicVideos
{
  std::vector<std::string> paths;
  int64_t changed{0};
};

struct Update
{
  KODI::MESSAGING::ThreadMessageCallback message;
  std::map<MediaSection, Sources> found;
  std::vector<Drive> drives;
  std::vector<EventPtr> log;
};

std::string GetStatus(const CVariant& drive)
{
  static const std::map<std::string, int, std::less<>> LABELS{
      {"identifying", 49000}, {"ready", 49001},  {"ripping", 49002},   {"checking", 49003},
      {"finished", 49004},    {"failed", 49005}, {"rip_failed", 49006}};

  const auto label{LABELS.find(drive["state"].asString())};
  if (label == LABELS.end())
    return "";

  const auto& strings{CServiceBroker::GetResourcesComponent().GetLocalizeStrings()};
  std::string status{strings.Get(label->second)};
  if (label->first != "ripping")
    return status;

  const int64_t total{drive["total_bytes"].asInteger()};
  const int64_t left{total - drive["cached_bytes"].asInteger()};
  const int64_t speed{drive["bytes_per_second"].asInteger()};
  if (total > 0)
    status += StringUtils::Format(" {}%", (total - left) * 100 / total);
  if (speed > 0 && left > 0)
    status += ", " + StringUtils::Format(strings.Get(49007), left / speed / 60 + 1);
  return status;
}

std::string GetFolder(const std::string& path, std::string folder)
{
  StringUtils::TrimLeft(folder, "/");
  URIUtils::AddSlashAtEnd(folder);
  CURL url{path};
  url.SetFileName(folder);
  return url.Get();
}

Shares GetShares(const std::string& name, const std::string& path, const CVariant& status)
{
  Shares shares;
  if (!status.isMember("shares"))
  {
    shares = {{{name, path}}, {{name, path}}};
    const std::string karaoke{path + "karaoke/"};
    if (XFILE::CDirectory::Exists(karaoke, false))
      shares.videos.emplace(CServiceBroker::GetResourcesComponent().GetLocalizeStrings().Get(49008),
                            karaoke);
    return shares;
  }

  for (auto it = status["shares"].begin_array(); it != status["shares"].end_array(); ++it)
  {
    const std::string folder{GetFolder(path, (*it)["path"].asString())};
    const std::string type{(*it)["type"].asString()};
    if (type == "video")
      shares.videos.emplace((*it)["name"].asString(), folder);
    else if (type == "music")
      shares.music.emplace((*it)["name"].asString(), folder);
  }
  return shares;
}

MusicVideos GetMusicVideos(const std::string& path, const CVariant& status)
{
  const CVariant& listed{status["music_videos"]};
  MusicVideos musicVideos;
  musicVideos.changed = listed["changed"].asInteger();
  for (auto it = listed["paths"].begin_array(); it != listed["paths"].end_array(); ++it)
    musicVideos.paths.emplace_back(GetFolder(path, it->asString()));
  return musicVideos;
}

void AddSongFolders(const std::string& path,
                    const CVariant& status,
                    std::vector<std::string>& folders)
{
  const CVariant& listed{status["youtube_videos"]["paths"]};
  for (auto it = listed.begin_array(); it != listed.end_array(); ++it)
    folders.emplace_back(GetFolder(path, it->asString()));
}

// Has the library read their NFO files. Content that someone chose for a folder is left alone.
bool ScanMusicVideos(const std::vector<std::string>& paths)
{
  CVideoDatabase database;
  if (!database.Open())
    return false;

  ADDON::AddonPtr addon;
  if (!CServiceBroker::GetAddonMgr().GetAddon(
          "metadata.local", addon, ADDON::ScraperTypeFromContent(ADDON::ContentType::MUSICVIDEOS),
          ADDON::OnlyEnabled::CHOICE_YES))
    return false;
  const auto scraper{std::dynamic_pointer_cast<ADDON::CScraper>(addon)};
  if (!scraper)
    return false;

  for (const std::string& path : paths)
  {
    KODI::VIDEO::SScanSettings settings;
    bool foundDirectly{false};
    database.GetScraperForPath(path, settings, foundDirectly);
    if (!foundDirectly && !settings.exclude)
    {
      scraper->SetPathSettings(ADDON::ContentType::MUSICVIDEOS, "");
      database.SetScraperForPath(path, scraper, {});
    }
    CVideoLibraryQueue::GetInstance().ScanLibrary(path, false, false);
  }
  return true;
}

bool GetDiscdStatus(const std::string& path, CVariant& status)
{
  CURL url{path};
  url.SetProtocol("http");
  url.SetFileName("api/v1/status");

  XFILE::CCurlFile http;
  http.SetTimeout(2);
  std::string body;
  return http.Get(url.Get(), body) && CJSONVariantParser::Parse(body, status);
}

void AddDrives(const CVariant& status, std::vector<Drive>& drives)
{
  for (auto it = status["drives"].begin_array(); it != status["drives"].end_array(); ++it)
  {
    std::string text{GetStatus(*it)};
    if (text.empty())
      continue;
    const std::string disc{(*it)["disc"].asString()};
    drives.push_back({disc.empty() ? (*it)["slot"].asString() : disc, std::move(text)});
  }
}

// discd sends its latest lines each time, so take those written after the last one seen
void AddLog(const std::string& name,
            const CVariant& status,
            int64_t& seen,
            std::vector<EventPtr>& log)
{
  int64_t newest{seen};
  for (auto it = status["log"].begin_array(); it != status["log"].end_array(); ++it)
  {
    const int64_t at{(*it)["at"].asInteger()};
    if (at <= seen)
      continue;
    log.emplace_back(std::make_shared<CDiscdLogEvent>(name, (*it)["message"].asString(), at));
    newest = std::max(newest, at);
  }
  seen = newest;
}

void ShowDrives(const std::vector<Drive>& drives)
{
  CGUIComponent* gui{CServiceBroker::GetGUI()};
  CGUIWindow* home{gui ? gui->GetWindowManager().GetWindow(WINDOW_HOME) : nullptr};
  if (!home)
    return;

  for (size_t i = 0; i < SHOWN_DRIVES; ++i)
  {
    const Drive drive{i < drives.size() ? drives[i] : Drive{}};
    const std::string prefix{StringUtils::Format("Discd.{}.", i + 1)};
    home->SetProperty(prefix + "Disc", drive.disc);
    home->SetProperty(prefix + "Status", drive.status);
  }
}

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
  static std::map<MediaSection, Sources> added;

  ShowDrives(update->drives);

  if (CEventLog* eventLog{CServiceBroker::GetEventLog()})
  {
    for (const EventPtr& event : update->log)
      eventLog->Add(event);
  }

  auto& settings{CMediaSourceSettings::GetInstance()};
  bool changed{false};
  for (const MediaSection section : {MediaSection::VIDEO, MediaSection::MUSIC})
  {
    const Sources& found{update->found[section]};
    for (const auto& [name, path] : added[section])
    {
      const auto it{found.find(name)};
      if (it == found.end() || it->second != path)
        changed |= settings.DeleteSource(section, name, path, true);
    }

    // Loading a profile clears the sources, so check them each time
    for (const auto& [name, path] : found)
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
    CLog::Log(LOGINFO, "CDiscdSources: {} found on the network", added[MediaSection::MUSIC].size());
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

bool CDiscdSources::KnowsVideoOf(const std::string& file)
{
  std::unique_lock lock(songFoldersLock);
  return std::ranges::any_of(songFolders, [&file](const std::string& folder)
                             { return StringUtils::StartsWith(file, folder); });
}

void CDiscdSources::Process()
{
  CZeroconfBrowser* browser{CZeroconfBrowser::GetInstance()};
  browser->AddServiceType(SERVICE_TYPE);
  browser->Start();

  Sources known;
  std::map<std::string, Shares> shares; // by the discd's path
  std::map<std::string, int64_t> logged; // when its last known log line was written
  std::map<std::string, int64_t> scanned; // when its music videos had changed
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

    std::vector<Drive> drives;
    std::vector<EventPtr> log;
    std::vector<std::string> folders;
    std::set<std::string> paths; // a discd can announce itself under several names
    Sources videos;
    Sources music;
    for (const auto& [name, path] : found)
    {
      if (!paths.insert(path).second)
        continue;

      CVariant status;
      if (GetDiscdStatus(path, status))
      {
        AddDrives(status, drives);
        AddLog(name, status, logged[path], log);
        AddSongFolders(path, status, folders);
        shares[path] = GetShares(name, path, status);

        const MusicVideos musicVideos{GetMusicVideos(path, status)};
        const auto last{scanned.find(path)};
        if (!musicVideos.paths.empty() &&
            (last == scanned.end() || last->second != musicVideos.changed) &&
            ScanMusicVideos(musicVideos.paths))
          scanned[path] = musicVideos.changed;
      }
      videos.insert(shares[path].videos.begin(), shares[path].videos.end());
      music.insert(shares[path].music.begin(), shares[path].music.end());
    }

    {
      std::unique_lock lock(songFoldersLock);
      songFolders = std::move(folders);
    }

    auto* update{new Update{
        {},
        {{MediaSection::VIDEO, std::move(videos)}, {MediaSection::MUSIC, std::move(music)}},
        std::move(drives),
        std::move(log)}};
    update->message = {&Apply, update};
    CServiceBroker::GetAppMessenger()->PostMsg(TMSG_CALLBACK, -1, -1,
                                               static_cast<void*>(&update->message));
    CThread::Sleep(POLL_INTERVAL);
  }
}
