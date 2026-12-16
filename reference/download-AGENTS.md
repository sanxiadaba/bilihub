# Agent 手册

Bilibili 视频下载库 + CLI。核心是封装 yt-dlp，不自己维护 B 站接口。这里只写改代码时必须遵守的规则。

## 硬规则

- 源码 UTF-8 无 BOM；中文注释和文档直接写，不要转义。
- 运行时依赖只有 `yt-dlp`；不要把 dsh-edge-bridge 写成硬依赖，它只是默认 CookieProvider 的外部命令。
- Cookie、token 一律不写进日志、异常消息、测试结果或提交内容；`.gitignore` 已屏蔽常见文件名，新增路径前先核对。
- 默认行为要克制：所有影响产出的能力都要有参数（清晰度、分 P、字幕、封面、元数据、输出模板、并发、重试）。
- 不在代码里偷偷全量下载分 P；多 P 且用户没给 `--parts` / `--all-parts` 时必须报明确错误。
- 服务/CLI 只在本机用；不要把 Cookie 发到任何远端。

## Cookie

- 库只认 `CookieProvider` 返回的 Cookie header 字符串；调用方可以注入任意实现。
- 默认 `BridgeCookieProvider` 调 `dshedge --json live cookies --url https://www.bilibili.com`，读日常已登录的 Edge 配置，只拼 bilibili.com 域名的 Cookie。
- Windows 上 npm 的 `dshedge.ps1` 不能被 Python 子进程直接执行，要回退到 `node ~/.dsh/browser/app/cli.mjs`。
- 默认 human 输出会截断 Cookie 值，所以必须带 `--json` 解析。
- 不依赖 Cookie-Editor 扩展：它在日常 Edge 配置里，不在 bridge 的 live 配置里。

## 测试

- 默认 `unittest`，测试不能依赖本机 Cookie、真实网络、真实下载目录。
- 要 patch `subprocess.run` 或 `sys.modules['yt_dlp']`，不要真装/真调 yt-dlp。
- 真实下载测试放 `tests/integration/`，只有环境变量 `BILI_DOWNLOADER_INTEGRATION=1` 时才跑。

## Git / GitHub

- 只有 Git / GitHub 走代理 `http://127.0.0.1:7890`；B 站请求和下载绝不要设 `HTTP_PROXY` / `HTTPS_PROXY`，会拖慢甚至卡死。
- 直接在 `main` 开发并 push；提交前跑 `python -m unittest discover -s tests -p 'test_*.py'`。
- 提交前看 `git status -sb`，确认没有误带 Cookie、下载产物或虚拟环境。
