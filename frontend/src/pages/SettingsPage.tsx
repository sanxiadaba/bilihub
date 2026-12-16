import { useEffect, useState } from "react";
import { clearCookie, fetchCookieStatus, saveCookie } from "../api/client";

type CookieStatus = {
  exists: boolean;
  path: string;
  length: number;
  status: string;
  message: string;
};

export function SettingsPage() {
  const [status, setStatus] = useState<CookieStatus | null>(null);
  const [cookie, setCookie] = useState("");
  const [message, setMessage] = useState("");

  async function load() {
    try {
      setStatus(await fetchCookieStatus());
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "读取登录态失败");
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function save() {
    try {
      setStatus(await saveCookie(cookie));
      setCookie("");
      setMessage("已保存 Cookie；归档与下载将共用这份登录态。");
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "保存失败");
    }
  }

  async function clear() {
    try {
      setStatus(await clearCookie());
      setMessage("已清除 Cookie。");
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "清除失败");
    }
  }

  return (
    <section className="settings-page">
      <h1>设置</h1>
      <h2>登录态</h2>
      <p className="hint">一份 Cookie 同时供归档与下载使用（热门榜走公开接口无需登录）；只保存在本机数据目录。</p>
      <p>当前状态：{status?.status ?? "读取中…"}</p>
      <p className="hint">路径：{status?.path ?? ""}</p>
      <textarea
        aria-label="Cookie 内容"
        placeholder="粘贴 SESSDATA=...; bili_jct=...，或 Netscape 导出内容"
        value={cookie}
        onChange={(event) => setCookie(event.target.value)}
        rows={4}
      />
      <div className="settings-actions">
        <button type="button" onClick={() => void save()}>保存 Cookie</button>
        <button type="button" onClick={() => void clear()}>清除 Cookie</button>
      </div>
      {message && <p className="hint" role="status">{message}</p>}
      <h2>数据</h2>
      <p className="hint">数据统一存放在项目 data/ 下：databases / images / downloads / logs。Cookie 不会写入日志或提交。</p>
    </section>
  );
}
