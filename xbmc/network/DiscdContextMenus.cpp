/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#include "DiscdContextMenus.h"

#include "FileItem.h"
#include "ServiceBroker.h"
#include "URL.h"
#include "dialogs/GUIDialogBusy.h"
#include "dialogs/GUIDialogKaiToast.h"
#include "filesystem/CurlFile.h"
#include "music/tags/MusicInfoTag.h"
#include "network/DiscdSources.h"
#include "resources/LocalizeStrings.h"
#include "resources/ResourcesComponent.h"
#include "threads/IRunnable.h"
#include "utils/JSONVariantParser.h"
#include "utils/Variant.h"
#include "video/VideoInfoTag.h"

#if defined(TARGET_ANDROID)
#include "messaging/ApplicationMessenger.h"

#include "platform/android/activity/XBMCApp.h"
#elif defined(TARGET_DARWIN_EMBEDDED)
#include "platform/darwin/ios-common/DarwinEmbedUtils.h"
#endif

#include <algorithm>
#include <initializer_list>
#include <string>
#include <string_view>

using namespace CONTEXTMENU;

namespace
{
#if defined(TARGET_ANDROID) || defined(TARGET_DARWIN_EMBEDDED)
constexpr bool HAS_YOUTUBE_APP{true};
#else
constexpr bool HAS_YOUTUBE_APP{false};
#endif

std::string GetFile(const CFileItem& item)
{
  // An item from the library has the file in its tag
  if (item.HasVideoInfoTag() && !item.GetVideoInfoTag()->m_strFileNameAndPath.empty())
    return item.GetVideoInfoTag()->m_strFileNameAndPath;
  if (item.HasMusicInfoTag() && !item.GetMusicInfoTag()->GetURL().empty())
    return item.GetMusicInfoTag()->GetURL();
  return item.GetDynPath();
}

class CVideoRequest : public IRunnable
{
public:
  explicit CVideoRequest(const std::string& file) : m_url(file)
  {
    m_url.SetProtocol("http");
    m_url.SetFileName("api/v1/youtube-video/" + m_url.GetFileName());
  }

  void Run() override
  {
    m_http.SetTimeout(10);
    std::string body;
    CVariant video;
    if (!m_http.Get(m_url.Get(), body) || !CJSONVariantParser::Parse(body, video))
      return;

    // It becomes part of a link to another app
    constexpr std::string_view ALLOWED{"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
                                       "0123456789-_"};
    const std::string id{video["id"].asString()};
    if (id.find_first_not_of(ALLOWED) == std::string::npos)
      m_id = id;
  }

  void Cancel() override { m_http.Cancel(); }

  const std::string& GetId() const { return m_id; }

private:
  CURL m_url;
  XFILE::CCurlFile m_http;
  std::string m_id;
};

void ShowProblem(uint32_t message)
{
  const auto& strings{CServiceBroker::GetResourcesComponent().GetLocalizeStrings()};
  CGUIDialogKaiToast::QueueNotification(CGUIDialogKaiToast::Info, strings.Get(49010),
                                        strings.Get(message));
}

void OpenYouTube([[maybe_unused]] const std::string& id)
{
#if defined(TARGET_ANDROID)
  // The app has another name on TVs, on Fire TV, and on phones
  const bool isOpen{std::ranges::any_of(
      std::initializer_list<const char*>{"com.google.android.youtube.tv",
                                         "com.amazon.firetv.youtube", "com.google.android.youtube"},
      [&id](const char* package)
      {
        return CXBMCApp::StartActivity(package, "android.intent.action.VIEW", "",
                                       "https://www.youtube.com/watch?v=" + id);
      })};
  if (isOpen)
    CServiceBroker::GetAppMessenger()->PostMsg(TMSG_MEDIA_PAUSE_IF_PLAYING);
  else
    ShowProblem(49012);
#elif defined(TARGET_DARWIN_EMBEDDED)
  CDarwinEmbedUtils::OpenURL("youtube://www.youtube.com/watch?v=" + id, [] { ShowProblem(49012); });
#endif
}
} // namespace

bool CPlayRealVideo::IsVisible(const CFileItem& item) const
{
  return HAS_YOUTUBE_APP && !item.IsFolder() && CDiscdSources::KnowsVideoOf(GetFile(item));
}

bool CPlayRealVideo::Execute(const std::shared_ptr<CFileItem>& item) const
{
  CVideoRequest request{GetFile(*item)};
  if (!CGUIDialogBusy::Wait(&request, 500, true))
    return true;

  if (request.GetId().empty())
    ShowProblem(49011);
  else
    OpenYouTube(request.GetId());
  return true;
}
