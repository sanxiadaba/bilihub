import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  clearHotLogs,
  fetchHotData,
  fetchHotLogs,
  refreshHot,
  type Hot100Data,
} from "../api/client";
import { FALLBACK_AVATAR, FALLBACK_COVER } from "../hot/placeholder";
import { formatDuration, formatNumber } from "../hot/format";
import { categoryOf, selectVideos, summarize, topBy } from "../hot/videos";
import type { StatKey, VideoItem } from "../hot/types";

type LogEntry = { time: string; level: string; message: string };

export function HotPage({ onArchive, onDownload }: { onArchive: (bvid: string) => void; onDownload: (bvid: string) => void }) {
  const [data, setData] = useState<Hot100Data | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [view, setView] = useState<"list" | "stats">("list");
  const [metric, setMetric] = useState<StatKey>("view");
  const [showLogs, setShowLogs] = useState(false);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [connected, setConnected] = useState(false);
  const [busy, setBusy] = useState(false);
  const socketRef = useRef<WebSocket | null>(null);

  const load = useCallback(async (signal?: AbortSignal) => {
    try {
      const next = await fetchHotData(signal);
      setData(next);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "加载失败");
    }
  }, []);

  useEffect(() => {
    document.title = "B站热门视频 TOP 100";
    void load();
    const timer = window.setInterval(() => void load(), 30_000);
    return () => window.clearInterval(timer);
  }, [load]);

  const videos = useMemo(() => data?.data ?? [], [data]);
  const visible = useMemo(() => selectVideos(videos, category, query, "rank"), [videos, category, query]);
  const summary = useMemo(() => summarize(videos), [videos]);
  const categories = summary.categories;
  const top = useMemo(() => topBy(videos, metric, 10), [videos, metric]);
  const maxTop = top.length ? (top[0]?.stat?.[metric] ?? 1) : 1;

  async function doRefresh() {
    if (busy) return;
    setBusy(true);
    try {
      await refreshHot();
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "刷新失败");
    } finally {
      setBusy(false);
    }
  }

  function toggleTheme() {
    const root = document.documentElement;
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
  }

  async function openLogs() {
    setShowLogs(true);
    try {
      const snapshot = await fetchHotLogs();
      setLogs(snapshot.logs);
    } catch {
      setLogs([]);
    }
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const socket = new WebSocket(`${proto}://${window.location.host}/api/logs/ws`);
    socket.onopen = () => setConnected(true);
    socket.onclose = () => setConnected(false);
    socket.onmessage = (event) => {
      const payload = JSON.parse(event.data) as { type?: string; data?: LogEntry };
      if (payload.type === "log" && payload.data) setLogs((prev) => [...prev, payload.data!]);
    };
    socketRef.current = socket;
  }

  function closeLogs() {
    socketRef.current?.close();
    socketRef.current = null;
    setConnected(false);
    setShowLogs(false);
  }

  return (
    <section className="hot-page">
      <header className="hot-header">
        <h1>B站热门视频 TOP 100</h1>
        <div className="hot-actions">
          <a
            aria-label="导出当前数据"
            href="/api/export"
            download=""
            className="hot-button"
          >
            导出
          </a>
          <button type="button" aria-label="刷新数据" className="hot-button" onClick={() => void doRefresh()}>
            {busy ? "刷新中…" : "刷新"}
          </button>
          <button type="button" aria-label="查看日志" className="hot-button" onClick={() => void openLogs()}>
            日志
          </button>
          <button type="button" aria-label="切换到深色/浅色主题" className="hot-button" onClick={toggleTheme}>
            主题
          </button>
        </div>
      </header>

      <div className="hot-toolbar">
        <input
          aria-label="搜索视频或UP主"
          placeholder="搜索视频或UP主"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        <select aria-label="分类筛选" value={category} onChange={(event) => setCategory(event.target.value)}>
          <option value="all">全部分类</option>
          {categories.map((item) => (
            <option key={item.name} value={item.name}>
              {item.name} ({item.count})
            </option>
          ))}
        </select>
        {view === "list" ? (
          <button type="button" aria-label="打开数据分析" onClick={() => setView("stats")}>
            数据分析
          </button>
        ) : (
          <button type="button" aria-label="返回列表" onClick={() => setView("list")}>
            返回列表
          </button>
        )}
      </div>

      {error && (
        <p className="error" role="alert">
          <span>{error}</span>
          <button type="button" aria-label="关闭提示" onClick={() => setError("")}>×</button>
        </p>
      )}

      {view === "stats" ? (
        <section className="stats-view" aria-label="数据分析">
          <div className="cards">
            <div className="card"><span className="label">总播放</span><strong>{formatNumber(summary.views)}</strong></div>
            <div className="card"><span className="label">总点赞</span><strong>{formatNumber(summary.likes)}</strong></div>
            <div className="card"><span className="label">总收藏</span><strong>{formatNumber(summary.favorites)}</strong></div>
            <div className="card"><span className="label">总投币</span><strong>{formatNumber(summary.coins)}</strong></div>
          </div>
          <div className="block">
            <div className="block-head">
              <h2>排行 TOP 10</h2>
              <div className="tabs" role="tablist" aria-label="排行指标">
                {(["view", "like", "coin", "favorite", "danmaku"] as StatKey[]).map((key) => (
                  <button
                    key={key}
                    type="button"
                    role="tab"
                    aria-selected={metric === key}
                    className={metric === key ? "active" : ""}
                    onClick={() => setMetric(key)}
                  >
                    {{ view: "播放", like: "点赞", coin: "投币", favorite: "收藏", danmaku: "弹幕" }[key]}
                  </button>
                ))}
              </div>
            </div>
            <ol className="top-list">
              {top.map((video, index) => (
                <li key={video.bvid}>
                  <span className="top-rank">{index + 1}</span>
                  <span className="top-main">
                    <span className="top-line">
                      <a href={`https://www.bilibili.com/video/${video.bvid}`} target="_blank" rel="noopener noreferrer">
                        {video.title}
                      </a>
                      <b>{formatNumber(video.stat?.[metric] ?? 0)}</b>
                    </span>
                    <span className="meter"><i style={{ width: `${Math.max(2, Math.round(((video.stat?.[metric] ?? 0) / maxTop) * 100))}%` }} /></span>
                    <span className="top-up">{video.owner.name} · {categoryOf(video)}</span>
                  </span>
                </li>
              ))}
            </ol>
          </div>
        </section>
      ) : (
        <section className="video-list" aria-label="视频列表">
          {!visible.length ? (
            <p className="empty">还没有数据，点右上角"刷新"抓一次。</p>
          ) : (
            <ol className="rows">
              {visible.map((video) => (
                <li key={video.bvid}>
                  <a
                    className="row"
                    href={`https://www.bilibili.com/video/${video.bvid}`}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <span className={`rank ${video.rank <= 3 ? "top" : ""}`}>{video.rank}</span>
                    <span className="cover">
                      <img src={video.pic || FALLBACK_COVER} alt="" width={160} height={90} loading="lazy" />
                      <span className="duration">{formatDuration(video.duration)}</span>
                    </span>
                    <span className="body">
                      <span className="title">{video.title}</span>
                      <span className="sub">
                        <img className="avatar" src={video.owner.face || FALLBACK_AVATAR} alt="" width={20} height={20} loading="lazy" />
                        <span className="up">{video.owner.name}</span>
                        <span className="category">{video.tname}</span>
                      </span>
                    </span>
                    <span className="stats">
                      <span><b>{formatNumber(video.stat.view)}</b>播放</span>
                      <span><b>{formatNumber(video.stat.like)}</b>点赞</span>
                      <span><b>{formatNumber(video.stat.coin)}</b>投币</span>
                      <span><b>{formatNumber(video.stat.danmaku)}</b>弹幕</span>
                    </span>
                  </a>
                  <span className="row-actions">
                    <button type="button" onClick={() => onArchive(video.bvid)}>归档</button>
                    <button type="button" onClick={() => onDownload(video.bvid)}>下载</button>
                  </span>
                </li>
              ))}
            </ol>
          )}
        </section>
      )}

      {showLogs && (
        <div className="log-dialog" role="dialog" aria-label="后台日志">
          <header>
            <strong>后台日志</strong>
            <span>{connected ? "已连接" : "未连接"}</span>
            <button type="button" aria-label="关闭日志" onClick={closeLogs}>×</button>
          </header>
          <div className="log-list">
            {logs.map((entry, index) => (
              <div className="log" key={`${entry.time}-${index}`}>
                <span>{entry.time}</span> <span>{entry.level}</span> <span>{entry.message}</span>
              </div>
            ))}
            <button type="button" onClick={() => void clearHotLogs().then(() => setLogs([]))}>清空</button>
          </div>
        </div>
      )}
    </section>
  );
}
