import { useCallback, useEffect, useState } from "react";
import {
  controlDownload,
  listDownloads,
  submitDownload,
  type DownloadTask,
} from "../api/client";

function extractBvid(value: string): string {
  const match = value.match(/BV[0-9A-Za-z]{10}/);
  return match ? match[0] : value.trim();
}

export function DownloadPage({ initialUrl }: { initialUrl?: string }) {
  const [rawUrl, setRawUrl] = useState(initialUrl || "");
  const [quality, setQuality] = useState("best");
  const [parts, setParts] = useState("");
  const [allParts, setAllParts] = useState(true);
  const [subtitles, setSubtitles] = useState(true);
  const [cover, setCover] = useState(true);
  const [metadata, setMetadata] = useState(true);
  const [anonymous, setAnonymous] = useState(false);
  const [tasks, setTasks] = useState<DownloadTask[]>([]);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const snapshot = await listDownloads();
      setTasks([...(snapshot.active ? [snapshot.active] : []), ...snapshot.queued, ...snapshot.recent]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "读取任务失败");
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 2000);
    return () => window.clearInterval(timer);
  }, [load]);

  async function submit() {
    setError("");
    const url = extractBvid(rawUrl);
    if (!url) {
      setError("请输入 B 站链接或 BV 号");
      return;
    }
    try {
      await submitDownload({
        url,
        quality,
        parts: parts.trim() || null,
        all_parts: allParts,
        subtitles,
        cover,
        metadata,
        anonymous,
      });
      void load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "提交失败");
    }
  }

  return (
    <section className="download-page">
      <h1>视频下载</h1>
      <p className="hint">视频、字幕、封面、元数据均可下载；多 P 请显式选择分 P 或全部。</p>
      {error && <p className="error" role="alert">{error}</p>}

      <div className="download-form">
        <label>
          链接或 BV 号
          <input value={rawUrl} onChange={(event) => setRawUrl(event.target.value)} placeholder="BV1xx411c7mD" />
        </label>
        <label>
          清晰度
          <select value={quality} onChange={(event) => setQuality(event.target.value)}>
            <option value="best">最高可用</option>
            <option value="1080">1080P</option>
            <option value="720">720P</option>
            <option value="480">480P</option>
            <option value="audio">仅音频</option>
          </select>
        </label>
        <label>
          分 P（如 1,3，留空表示全部）
          <input value={parts} onChange={(event) => setParts(event.target.value)} />
        </label>
        <label><input type="checkbox" checked={allParts} onChange={(e) => setAllParts(e.target.checked)} /> 全部 P</label>
        <label><input type="checkbox" checked={subtitles} onChange={(e) => setSubtitles(e.target.checked)} /> 字幕</label>
        <label><input type="checkbox" checked={cover} onChange={(e) => setCover(e.target.checked)} /> 封面</label>
        <label><input type="checkbox" checked={metadata} onChange={(e) => setMetadata(e.target.checked)} /> 元数据</label>
        <label><input type="checkbox" checked={anonymous} onChange={(e) => setAnonymous(e.target.checked)} /> 匿名（不读取 Cookie）</label>
        <button type="button" onClick={() => void submit()}>开始下载</button>
      </div>

      <h2>任务列表</h2>
      <ul className="download-tasks">
        {tasks.length === 0 && <li className="empty">暂无下载任务</li>}
        {tasks.map((task) => (
          <li key={task.id}>
            <span className="status">{task.status}</span>
            <span className="id">{task.id}</span>
            <span className="progress">{String(task.progress?.percent ?? "")}</span>
            {(task.status === "running" || task.status === "queued") && (
              <button type="button" onClick={() => void controlDownload(task.id, "stop")}>停止</button>
            )}
            {task.error && <span className="error-text">{task.error}</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}
