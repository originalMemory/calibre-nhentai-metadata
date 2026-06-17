#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nhentai API v2 客户端（基于 Calibre browser）。"""

from __future__ import (unicode_literals, division, absolute_import, print_function)

import json
from typing import Any, TypeVar
from urllib.parse import urlencode

from nhentai_models import (
    CdnConfig,
    GalleryDetail,
    GalleryListItem,
    PaginatedGalleries,
)

__license__ = 'GPL v3'

T = TypeVar('T')


def get_tags_by_type(gallery: GalleryDetail, tag_type: str) -> list[str]:
    """按 tag type 提取名称列表。"""
    return [tag.name for tag in gallery.tags if tag.type == tag_type]


def build_media_url(cdn_config: CdnConfig, path: str, *, thumb: bool = False) -> str:
    """拼接 CDN 图片/缩略图 URL。"""
    servers = cdn_config.thumb_servers if thumb else cdn_config.image_servers
    if not servers:
        key = 'thumb_servers' if thumb else 'image_servers'
        raise ValueError(f'CDN 配置缺少 {key}')
    base = servers[0].rstrip('/')
    return f'{base}/{path.lstrip("/")}'


class NhentaiClient:
    """nhentai 官方 API v2 客户端。"""

    BASE_URL = 'https://nhentai.net'
    DEFAULT_USER_AGENT = 'Calibre-nhentai-metadata/1.0'

    def __init__(self, api_key: str, net, log=None):
        self.api_key = api_key
        self.net = net
        self.log = log
        self._cdn_config: CdnConfig | None = None

    def _headers(self) -> dict[str, str]:
        return {
            'User-Agent': self.DEFAULT_USER_AGENT,
            'Authorization': f'Key {self.api_key}',
            'Accept': 'application/json',
        }

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        proxy=None,
        timeout: int = 30,
        abort=None,
    ) -> Any:
        url = f'{self.BASE_URL}{path}'
        if params:
            url = f'{url}?{urlencode(params)}'
        resp = self.net.request(
            url,
            method=method,
            headers=self._headers(),
            proxy=proxy,
            timeout=timeout,
            abort=abort,
        )
        raw = resp.read()
        if not raw:
            return None
        return json.loads(raw.decode('utf-8'))

    @staticmethod
    def _parse(model: type[T], data: Any) -> T:
        return model.from_dict(data)

    def gallery_exists(self, gallery_id: int, *, proxy=None, timeout=30, abort=None) -> bool:
        try:
            self.get_gallery(gallery_id, proxy=proxy, timeout=timeout, abort=abort)
            return True
        except Exception as exc:
            if self.log:
                self.log.info(f'gallery {gallery_id} 不存在或无法访问: {exc}')
            return False

    def get_cdn_config(self, *, proxy=None, timeout=30, abort=None) -> CdnConfig:
        if self._cdn_config is None:
            self._cdn_config = self._parse(
                CdnConfig,
                self._request_json('GET', '/api/v2/cdn', proxy=proxy, timeout=timeout, abort=abort),
            )
        return self._cdn_config

    def search_galleries(
        self,
        query: str,
        sort: str = 'date',
        page: int = 1,
        per_page: int = 25,
        *,
        proxy=None,
        timeout=30,
        abort=None,
    ) -> PaginatedGalleries:
        return self._parse(
            PaginatedGalleries,
            self._request_json(
                'GET',
                '/api/v2/search',
                params={'query': query, 'sort': sort, 'page': page, 'per_page': per_page},
                proxy=proxy,
                timeout=timeout,
                abort=abort,
            ),
        )

    def get_gallery(
        self,
        gallery_id: int,
        *,
        proxy=None,
        timeout=30,
        abort=None,
    ) -> GalleryDetail:
        return self._parse(
            GalleryDetail,
            self._request_json(
                'GET',
                f'/api/v2/galleries/{gallery_id}',
                proxy=proxy,
                timeout=timeout,
                abort=abort,
            ),
        )
