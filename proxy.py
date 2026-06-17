#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nhentai 元数据插件的代理配置解析。"""

from __future__ import (unicode_literals, division, absolute_import, print_function)

import base64
import re
from typing import Optional, Dict

__license__ = 'GPL v3'


class ProxyConfig:
    """解析并保存带认证的代理配置。"""

    # 格式：[scheme://][username:password@]host:port
    _PROXY_RE = re.compile(
        r'^(?:(?P<scheme>https?|socks5?)://)?'
        r'(?:(?P<username>[^:@]+):(?P<password>[^@]+)@)?'
        r'(?P<host>[^:/]+)'
        r'(?::(?P<port>\d+))?$'
    )

    def __init__(self, proxy_string: Optional[str]):
        self.raw = proxy_string or ''
        stripped = proxy_string.strip() if proxy_string else ''
        self.enabled = bool(stripped)
        self.proxy_url: Optional[str] = None
        self.auth_header: Optional[str] = None
        self.proxy_dict: Dict[str, str] = {}

        if self.enabled:
            self._parse(stripped)

    def _parse(self, proxy_string: str) -> None:
        """将代理字符串解析为 URL 与认证头。"""
        m = self._PROXY_RE.match(proxy_string)
        if not m:
            # 无法解析时原样使用
            self.proxy_url = proxy_string
            self.proxy_dict = {'http': proxy_string, 'https': proxy_string}
            return

        scheme = m.group('scheme') or 'http'
        username = m.group('username')
        password = m.group('password')
        host = m.group('host')
        port = m.group('port')
        host_port = f'{host}:{port}' if port else host

        # 凭据不嵌入 URL，改用 Proxy-Authorization 头
        self.proxy_url = f'{scheme}://{host_port}'
        self.proxy_dict = {
            'http': self.proxy_url,
            'https': self.proxy_url,
        }

        if username and password:
            credentials = base64.b64encode(
                f'{username}:{password}'.encode('utf-8')
            ).decode('ascii')
            self.auth_header = f'Proxy-Authorization: Basic {credentials}'

    def get_proxy_dict(self) -> Dict[str, str]:
        """返回适用于 browser.set_proxies() 的代理字典。"""
        return self.proxy_dict if self.enabled else {}

    def as_browser_headers(self) -> list:
        """返回代理认证相关的请求头列表。"""
        if self.enabled and self.auth_header:
            name, _, value = self.auth_header.partition(': ')
            return [(name, value)]
        return []
