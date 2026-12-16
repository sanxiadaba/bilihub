# BiliHub · B站工具箱

把三个 B 站本地工具合成一个产品：**归档**（评论/楼中楼/弹幕 → SQLite）、**热门**（TOP100 看板）、**下载**（视频/字幕/封面/元数据）。单一后端、单一前端、单一数据目录、单一 CLI；三个模块共享登录、HTTP 客户端、任务队列和进度。

## 启动

```powershell
python run.py                 # http://127.0.0.1:8001，自动开浏览器
python run.py --no-browser
python run.py --port 8010     # 端口被占用会自动顺延
python run.py --data-dir D:\bili
python run.py --rebuild       # 强制重建前端
```

启动器会创建 `.venv`、安装 `requirements.txt`、必要时用 pnpm 构建前端，再启动 FastAPI 服务。也可以双击 `start.cmd`。

## 模块

| 模块 | 入口 | 能力 |
| --- | --- | --- |
| 归档 `/` | 原 bilibili-comment-danmaku-tool | 单视频/UP 主批量归档、评论与弹幕浏览筛选统计、CSV/SQLite/JSON 导出与再导入、多库管理、扫码或粘贴 Cookie、任务暂停/恢复/停止、六条数据安全保护 |
| 热门 `/hot` | 原 bilibili-hot100 | TOP100 抓取、封面头像 md5 本地缓存、断网看旧数据、快照与后台刷新、统计视图、日志 WebSocket、JSON 导出、明暗主题 |
| 下载 `/download` | 原 bilibili-video-downloader | yt-dlp 封装：清晰度/分 P/字幕/封面/元数据显式参数，主机白名单、域限定临时 Cookie、后台可停止任务 |
| 设置 `/settings` | 新增 | 统一登录态：一份 Cookie 同时供归档与下载使用；数据目录说明 |

跨模块联动：热门列表每行可「归档 / 下载」，归档详情可「下载本视频」。

## 目录

```
backend/            归档原模块（server.py / bilibili_comment_danmaku/ / 任务服务）+
                    core/（配置/路径/Cookie/HTTP/安全/静态/队列/日志）+
                    routers/（archive/hot/download/system）+
                    hot_server/、bilibili_video_downloader/、workers/
frontend/           React 19 + Vite + TypeScript + Tailwind 单一 SPA
tests/backend/      归档测试（原样）
backend/tests/hot/、backend/tests/download/   热门与下载测试
tests/e2e/          三条离线冒烟（归档/热门/下载）
data/               运行时数据：databases/ images/ downloads/ space_cache/ exports/ logs/ cookie.txt snapshot.json
```

## 数据迁移

三个旧仓库已彻底删除（其登录态 `cookie.txt` 已并入本项目的 `data/`）。`migrate_legacy.py` 保留为一次性工具：若日后从备份/远端恢复旧仓库，可用它把旧数据合并到统一目录：

```powershell
python migrate_legacy.py --data-dir data
```

覆盖 `databases/`、`comment_danmaku.db`（走原迁移逻辑）、`cookie.txt`、`exports/`、`space_cache/`、退避状态、WBI 缓存、`snapshot.json`、`images/`；默认跳过已存在文件，`--force` 才覆盖。

## 安全与网络

- 服务只绑定 `127.0.0.1`；非本机 Host 返回 403。
- 所有状态变更请求要求本机 Origin + `X-Bilibili-Tool-Request: 1`（浏览器客户端自动加头）；WebSocket 握手仅 same-origin（浏览器无法设置自定义头）。
- B 站流量永远直连：共享 HTTP 客户端禁用环境代理，yt-dlp 强制 `proxy=""`；Git/GitHub 代理只在 git 配置层。
- Cookie 不写日志、不进异常消息、不提交；下载 Cookie 写入域限定临时 Netscape 文件，用完即删。
- 归档保留六条数据安全规则（远端缩水拒绝覆盖、空弹幕不覆盖、未知点赞保留旧值、删除可重试、冷却期可停止、少量结果不清库）；热门保留 `<90` 判失败、失败保留旧快照、原子写、启动加载快照。

## 测试

```powershell
pnpm test:backend     # 归档 + 热门 + 下载三套 unittest
pnpm test:frontend    # Vitest
pnpm build:dist       # tsc + vite build
pnpm e2e              # Playwright 离线冒烟（需先启动服务）
```

后端测试默认不依赖网络、Cookie、真实数据库或真实下载。Windows 与 WSL 都跑归档后端测试：

```bash
python3 -B -m unittest discover -s tests/backend -p 'test_*.py'
```

不使用 GitHub Actions；不接远端；不做跨机操作。

## 打包（Windows）

```powershell
pnpm package:windows   # 前端构建 + Nuitka 打包，产物在 release/bilihub/bilihub.exe
```

需要 Python 3.11+、Node 22.12+、pnpm；Nuitka 由 uvx 取用或需已安装。图标源是 `assets/app-icon.png`。

## CLI

```powershell
python backend/cli.py archive fetch-video BV1xx411c7mD
python backend/cli.py hot status
python backend/cli.py download "https://www.bilibili.com/video/BV1xx411c7mD" --all-parts
```

统一 CLI 透传归档与原下载 CLI 的全部参数；热门提供 `refresh/status`。归档 CLI **移除了 `--proxy`**：对 B 站流量注入代理违反直连硬规则。
