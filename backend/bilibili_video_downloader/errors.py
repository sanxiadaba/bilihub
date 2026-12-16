"""库自己的异常类型。"""


class DownloaderError(Exception):
    """所有异常的基类。"""


class CookieError(DownloaderError):
    """取 Cookie 或解析 Cookie 失败。"""


class BridgeCookieError(CookieError):
    """通过 dsh-edge-bridge 取 Cookie 失败。"""


class DependencyMissingError(DownloaderError):
    """缺少运行时依赖（例如 yt-dlp）。"""


class DownloadFailedError(DownloaderError):
    """下载过程中失败。"""


class ConfigurationError(DownloaderError):
    """参数组合不合法。"""
