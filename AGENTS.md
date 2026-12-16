# BiliHub Agent 手册

三合一 B 站本地工具（Python FastAPI + React 19）。运行与结构见 `README.md`，这里只写改动时必须遵守的规则。三个来源项目的规则已合并于此：`reference/archive-AGENTS.md`、`reference/download-AGENTS.md`、热门 README 的约束。

## 硬规则

- 源码 UTF-8 无 BOM；中文直接写，不转义。终端乱码先跑 `pnpm test:encoding`，不要据此改文件编码。
- 不提交 `data/`、`logs/`、`dist/`、`release/`、`node_modules/`、`.venv/`、Cookie、数据库、`.env`、缓存文件。
- Git / GitHub 走代理 `http://127.0.0.1:7890`；**B 站请求与下载绝不要设 `HTTP_PROXY`/`HTTPS_PROXY`**，必须直连。
- 服务只绑定 loopback，无鉴权，不要加远程访问。
- 不使用 GitHub Actions：不新增 `.github/workflows`、CI 或自动发版。
- 前端命令用 `pnpm`；额外 Python 工具用 `uv` 或 pip（venv 内）。

## 安全

- Cookie、token 不写日志、异常消息、测试输出或提交内容。
- mutating 请求必须带本机 Origin + `X-Bilibili-Tool-Request: 1`；WebSocket 例外（浏览器不能设自定义头），仅 same-origin。
- 下载只接受 bilibili.com / bilibili.cn / b23.tv；Cookie 写域限定临时 Netscape 文件，用完即删；yt-dlp 强制 `proxy=""`。
- 统一 CLI 不提供 `--proxy`（对 B 站注入代理违反直连规则）。

## 数据安全

- SQLite 是事实来源；改 schema 必须能在用户已有 `.db` 上跑通（`ensure_schema_if_needed`），不丢数据。
- 归档：覆盖评论传 `guard_shrink=True`；远端弹幕为空不覆盖；点赞未知保留旧值；删除/导出一次只作用一个具体库，聚合视图显式拒绝；写库 `IN (...)` 不超过 SQLite 变量上限；删除任务可重试。
- 热门：少于 `MIN_VIDEOS=90` 判失败并保留旧快照；失败不发布；快照原子写；启动先加载快照；`is_partial` 标记降级数据。
- 迁移旧数据只读复制，不删旧仓库；默认跳过已存在目标。

## 后端

- 归档业务尽量留在原模块（`server.py`、`bilibili_comment_danmaku/`、`space_archive.py`、`video_tasks.py`、`archive_delete_tasks.py`、`task_queue.py`）；HTTP 接线走 `core/archive_adapter.py`，不要把 20 个 `handle_*` 复制一遍。
- 归档长任务进各自 TaskQueue，能暂停/恢复/停止并落盘；评论/弹幕刷新是同步请求，响应停止标志，冷却可中断。
- 下载走独立子进程 worker（`workers/download_worker.py`），JSON 行 IPC；停止用 STOP + 超时强杀；半文件只上报不静默删。
- 热门刷新进统一队列并写 `/api/progress`；`store.py` 内部的 `is_updating` 去重保留。
- 日志走 `app_logging.py`，敏感字段脱敏。

## 前端

- 统一 SPA 入口 `frontend/src/App.tsx`；API 全走 `api/client.ts`，mutating 请求自动加防护头。
- 每个覆盖状态的请求带 AbortController 或单调序号；大列表用 `VirtualList`；界面紧凑、可扫描、中文优先，不加动画装饰。
- 热门 React 页必须保留 E2E 契约（URL、class、aria-label、标题）；变更 DOM 时同步更新 `tests/e2e/`。
- 改界面文案、布局或主流程时同步更新 `README.md` 与截图。

## 测试与验证

- 测试不依赖本机 Cookie、网络、真实数据库或真实下载；下载真实测试由 `BILI_DOWNLOADER_INTEGRATION=1` 门控。
- 归档行为改动用 unittest，前端行为用 Vitest；安全/静态层用 TestClient 对齐 `test_http_hardening.py`。
- 归档后端测试在 Windows 与 WSL 各跑一遍。
- 三条离线 E2E 冒烟必须覆盖归档、热门、下载。
