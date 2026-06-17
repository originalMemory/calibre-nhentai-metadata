#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nhentai 元数据插件的网络层（限速 + 中止支持 + 网络错误重试）。"""

from __future__ import (unicode_literals, division, absolute_import, print_function)

import time
import threading
from typing import Optional, Dict, List

__license__ = 'GPL v3'

try:
    import urllib.error as urllib_error
except ImportError:
    urllib_error = None

# 首次失败后额外重试次数
_NETWORK_RETRY_COUNT = 2


class NetworkClient:
    """带请求限速、网络错误重试与用户中止检测的 HTTP 客户端。"""

    def __init__(self, browser, rate_limit_seconds: float = 1.0):
        self.browser = browser
        self.rate_limit = rate_limit_seconds
        self._last_request_time = 0.0
        self._lock = threading.Lock()

    def request(
        self,
        url: str,
        method: str = 'GET',
        data: Optional[bytes] = None,
        headers: Optional[Dict[str, str]] = None,
        cookies: Optional[List[Dict[str, str]]] = None,
        proxy: Optional[Dict[str, str]] = None,
        timeout: int = 30,
        abort=None,
    ):
        """发起 HTTP 请求；网络错误时按 rate_limit 等待后最多重试 2 次。"""
        last_exc = None
        for attempt in range(_NETWORK_RETRY_COUNT + 1):
            try:
                return self._request_once(
                    url,
                    method=method,
                    data=data,
                    headers=headers,
                    cookies=cookies,
                    proxy=proxy,
                    timeout=timeout,
                    abort=abort,
                )
            except Exception as exc:
                if self._should_not_retry(exc):
                    raise
                last_exc = exc
                if attempt >= _NETWORK_RETRY_COUNT:
                    raise
                time.sleep(self.rate_limit)
                if abort and abort.is_set():
                    raise Exception('用户已取消请求')
        if last_exc is not None:
            raise last_exc

    def _request_once(
        self,
        url: str,
        method: str = 'GET',
        data: Optional[bytes] = None,
        headers: Optional[Dict[str, str]] = None,
        cookies: Optional[List[Dict[str, str]]] = None,
        proxy: Optional[Dict[str, str]] = None,
        timeout: int = 30,
        abort=None,
    ):
        """单次 HTTP 请求（含限速）。"""
        with self._lock:
            if abort and abort.is_set():
                raise Exception('用户已取消请求')

            elapsed = time.time() - self._last_request_time
            if elapsed < self.rate_limit:
                time.sleep(self.rate_limit - elapsed)
                if abort and abort.is_set():
                    raise Exception('限速等待期间用户已取消')

            br = self.browser.clone_browser()

            if proxy:
                br.set_proxies(proxies=proxy, proxy_bypass=lambda hostname: False)

            if cookies:
                for cookie in cookies:
                    br.set_cookie(
                        name=cookie['name'],
                        value=cookie['value'],
                        domain=cookie['domain'],
                        path=cookie['path'],
                    )

            if headers:
                br.addheaders = [(k, v) for k, v in headers.items()]

            self._last_request_time = time.time()

            if method == 'POST' and data:
                return br.open_novisit(url, data=data, timeout=timeout)
            return br.open_novisit(url, timeout=timeout)

    @staticmethod
    def _should_not_retry(exc: Exception) -> bool:
        """用户取消或非网络类错误不重试。"""
        msg = str(exc)
        if '用户已取消' in msg or '用户已取消请求' in msg:
            return True
        if urllib_error and isinstance(exc, urllib_error.HTTPError):
            code = getattr(exc, 'code', 0)
            return code not in (408, 429) and code < 500
        if isinstance(exc, (OSError, ConnectionError, TimeoutError)):
            return False
        if urllib_error and isinstance(exc, urllib_error.URLError):
            return False
        # Calibre/urllib 其它底层网络异常
        exc_name = type(exc).__name__
        if exc_name in ('URLError', 'HTTPError', 'TimeoutError', 'SocketTimeout'):
            return False
        return True
