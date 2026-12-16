// 单一 SPA 路由：归档 / 热门 / 下载 / 设置。

import { useEffect, useState } from "react";
import { AppShell, type ModuleKey } from "./components/AppShell";
import { DanmakuPage } from "./pages/DanmakuPage";
import { DownloadPage } from "./pages/DownloadPage";
import { HotPage } from "./pages/HotPage";
import { SettingsPage } from "./pages/SettingsPage";
import { VideoDetailPage } from "./pages/VideoDetailPage";
import { VideoLibraryPage } from "./pages/VideoLibraryPage";

function parseLocation() {
  const url = new URL(window.location.href);
  return { path: url.pathname, query: url.searchParams };
}

function App() {
  const [location, setLocation] = useState(parseLocation);

  useEffect(() => {
    const sync = () => setLocation(parseLocation());
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, []);

  const navigate = (href: string) => {
    window.history.pushState({}, "", href);
    window.dispatchEvent(new PopStateEvent("popstate"));
  };

  const { path, query } = location;
  const danmakuMatch = path.match(/^\/danmaku\/(BV[0-9A-Za-z]{10})/);
  if (danmakuMatch) {
    return <AppShell active="archive"><DanmakuPage bvid={danmakuMatch[1]} /></AppShell>;
  }

  const detailMatch = path.match(/^\/video\/(BV[0-9A-Za-z]{10})/);
  if (detailMatch) {
    return <AppShell active="archive"><VideoDetailPage bvid={detailMatch[1]} /></AppShell>;
  }

  if (path.startsWith("/hot")) {
    return (
      <AppShell active="hot">
        <HotPage
          onArchive={(bvid) => navigate(`/video/${bvid}`)}
          onDownload={(bvid) => navigate(`/download?url=${encodeURIComponent(bvid)}`)}
        />
      </AppShell>
    );
  }

  if (path.startsWith("/download")) {
    return <AppShell active="download"><DownloadPage initialUrl={query.get("url") || ""} /></AppShell>;
  }

  if (path.startsWith("/settings")) {
    return <AppShell active="settings"><SettingsPage /></AppShell>;
  }

  return <AppShell active="archive"><VideoLibraryPage /></AppShell>;
}

export default App;
