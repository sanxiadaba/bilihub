# bilibili-video-downloader

给其它工具复用的 B 站视频下载库（Python）+ CLI。核心封装 [yt-dlp](https://github.com/yt-dlp/yt-dlp)：视频、字幕、分 P、封面、元数据都能下，**所有开关显式给参数**，不在库里偷偷替你做太多默认。

## 设计原则

- **灵活、强大、简洁、实用**：库暴露 `DownloadOptions` 和 `CookieProvider` 接口，CLI 每个能力都有参数。
- **不硬依赖 dsh-edge-bridge**：默认 Cookie 走 bridge，但你也可以注入自己的 cookie 字符串或 provider。
- **不碰 Cookie-Editor 扩展**：它装在日常 Edge 配置里，bridge 的 live 配置没有；直接走 bridge 的 CDP cookies 接口。
- **分 P 要显式**：多 P 视频不指定 `--parts` 或 `--all-parts` 会报错，不会默默全下。

## 安装

```powershell
# 从源码（建议用 venv）
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
```

装好后可执行文件 `bili-dl` 就在 PATH 上；也可以 `python -m bilibili_video_downloader.cli ...`。

## 作为库使用

```python
from bilibili_video_downloader import (
    BilibiliVideoDownloader,
    DownloadOptions,
    StringCookieProvider,
)

options = DownloadOptions(
    url="https://www.bilibili.com/video/BV1xx411c7mD",
    quality="1080",          # best / 1080 / 720 / 480 / audio，或直接写 yt-dlp format 串
    parts="1,3",             # 只下第 1、3 P；全部则 all_parts=True
    output="{uploader}/{title}_{bvid}/P{p:02}-{ptitle}.{ext}",
    subtitles=True,
    cover=True,
    metadata=True,
)

# 手动注入 cookie
downloader = BilibiliVideoDownloader(options, cookie_provider=StringCookieProvider("SESSDATA=...; bili_jct=..."))
result = downloader.download()
print(result.files)

# 默认：不传 cookie_provider 就调 dsh-edge-bridge 取 cookie
default_downloader = BilibiliVideoDownloader(options)
info = default_downloader.extract_info()   # 只解析、不下载
```

把上面示例里的 BV 号换成你自己的视频。`--output` 是 yt-dlp 风格的模板；`{uploader}`、`{title}`、`{bvid}`、`{p}`、`{ptitle}`、`{playlist_title}`、`{ext}` 在传给 yt-dlp 前会被翻译成对应的 `%(field)s` 字段。也可以直接写 `%(uploader)s/...` 这种原生字段。注意：多 P 时 `{title}` / `{ptitle}` 是当前 P 的标题，整视频标题用 `{playlist_title}`。

库里 `DownloadOptions.extra` 和 `BilibiliVideoDownloader(..., ydl_opts={...})` 可以把任意 yt-dlp 参数透传/覆盖，例如自定义后处理。输出模板是本机路径，可以写绝对路径或含 `..` 的相对路径——这由调用方自己负责，库不会限制。

## CLI

```powershell
# 默认从 dsh-edge-bridge 取 cookie，下最高可用画质
bili-dl "https://www.bilibili.com/video/BV1xx411c7mD" --all-parts

# 只下第 1、3 P，锁 1080P，字幕要中文+英文
bili-dl BV1xx411c7mD --parts 1,3 --quality 1080 --subtitle-langs "zh-Hans,en-US"

# 手动给 cookie / 匿名 / 从 Netscape cookie 文件读
bili-dl BV1xx411c7mD --cookie "SESSDATA=...; bili_jct=..."
bili-dl BV1xx411c7mD --no-cookie
bili-dl BV1xx411c7mD --cookie-file cookies.txt

# 给别的程序用：机器可读输出
bili-dl BV1xx411c7mD --all-parts --json
```

完整参数见 `bili-dl --help`。常用的：

| 参数 | 作用 |
| --- | --- |
| `--quality` | `best` / `1080` / `720` / `480` / `audio`，任意数字高度（如 `360`），或原生 yt-dlp format 串 |
| `--format` | 直接覆盖，传原生 yt-dlp format 串 |
| `--parts` / `--all-parts` | 指定 P 序号 / 全部 P；多 P 必给其一 |
| `--output` | 输出模板，见上文 |
| `--cookie` / `--cookie-file` / `--no-cookie` | 手动 cookie / 文件 / 匿名 |
| `--cookie-command` / `--cookie-url` / `--cookie-profile` | 覆盖 bridge 命令 / 取 Cookie 的 URL / 选 live（默认）或 automation 配置 |
| `--subtitles` / `--no-subtitles` / `--subtitle-langs` / `--no-auto-subtitles` / `--subtitles-format` | 字幕开关、语言、格式 |
| `--cover` / `--no-cover` | 封面文件 |
| `--metadata` / `--no-metadata` | `info.json` 元数据 |
| `--merge-format` / `--ffmpeg-path` | 合并格式与 ffmpeg 路径 |
| `--retries` / `--fragment-retries` / `--concurrent-fragments` / `--concurrent-downloads` / `--socket-timeout` / `--no-continue` / `--limit-rate` | 网络与并发参数 |
| `--overwrite` / `--ignore-errors` / `--dry-run` / `--quiet` | 行为开关 |

默认落盘：合并后的 `.mp4`、封面图、常用字幕、`info.json`。弹幕默认不下载（yt-dlp 本身也不做弹幕烧录）；字幕语言默认 `zh-Hans,zh-Hant,zh-CN,en-US,-danmaku`，要全部语言传 `--subtitle-langs all,-danmaku`。

URL 可以传完整链接，也可以直接传裸 `BV1xx411c7mD` / `av123`，库会自动补成 B 站链接。

## Cookie

默认 `BridgeCookieProvider` 执行：

```powershell
dshedge --json live cookies --url https://www.bilibili.com
```

`live` 表示读你**日常已登录**的 Edge 配置（automation 配置通常是空的）。只把域名属于 `bilibili.com` 的 Cookie 拼成 header。要求 dsh-edge-bridge 已装且 daily Edge 已 `dshedge live ensure`。Windows 上如果 PATH 里只有 npm 的 `dshedge.ps1`（Python 子进程不能直接执行），会自动回退到 `node ~/.dsh/browser/app/cli.mjs`。

可用 `--cookie-profile automation` 改成读 automation 配置；用 `--no-cookie` 走匿名（1080P 以上大概率拿不到）。

Cookie 不会写日志、不会进异常消息，也不会提交到仓库。传给 yt-dlp 时会写入一个临时 Netscape cookie 文件（`cookiefile`），按 `.bilibili.com` 域名限定作用域，用完立即删除；B 站链接还会经过主机白名单校验，非 B 站域名直接拒绝。`--json` 模式下 yt-dlp 输出走 stderr，stdout 只有机器可读 JSON。

## 代理

只有 Git / GitHub 走 `http://127.0.0.1:7890`。**B 站请求和下载不要设 `HTTP_PROXY` / `HTTPS_PROXY`**，绕代理会明显变慢甚至卡住。库在给 yt-dlp 的参数里显式设了 `proxy: ""`，会忽略环境里的代理变量，保证 B 站流量直连。

## 测试

```powershell
python -m unittest discover -s tests -p 'test_*.py'
```

默认单测不碰网络、Cookie、真实 yt-dlp。真实下载集成测试：

```powershell
$env:BILI_DOWNLOADER_INTEGRATION='1'
$env:BILI_TEST_URL='https://www.bilibili.com/video/BV...'
python -m unittest discover -s tests/integration -p 'test_*.py'
```

## License

MIT，见 [LICENSE](LICENSE)。
